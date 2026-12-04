"""T6/T8 (+ CHANGES_v2): fit ALS scenarios, score top-K (repeat and novel), evaluate on targets all/organic/rec."""
import argparse
import json

from pyspark.sql import functions as F

from fbloop import interactions as ia
from fbloop.als import fit_als, save_factors
from fbloop.baselines import fill_missing_users, mostpop_list, mostpop_novel_recs
from fbloop.config import ALS_DEFAULT, DW_WEIGHTS, K_CAND, K_REC, PATHS, SEED
from fbloop.evalrun import check_recs, evaluate_run, mode_suffix
from fbloop.perf import check, dir_size_bytes, log_event_summary, step
from fbloop.recommend import crosscheck_with_spark, topk_from_factors
from fbloop.results import extra_hp_sets, hp_run_id, hp_sets
from fbloop.spark import get_spark

# scenario -> (w, binary, profile_col for poplift_input, fallback popularity column)
SCEN = {"full": (DW_WEIGHTS[0], False, "arp_profile", "pop"), "dw_0.5": (DW_WEIGHTS[1], False, "arp_profile", "pop"),
        "organic": (DW_WEIGHTS[2], False, "arp_profile_org", "pop_org"),
        "full_sub": (1.0, False, "arp_profile", "pop_org"), "full_bin": (1.0, True, "arp_profile", "pop")}
ap = argparse.ArgumentParser()
ap.add_argument("--phase", choices=["val", "test"], required=True)
ap.add_argument("--scenarios", nargs="+", choices=list(SCEN), default=["full"])
ap.add_argument("--hp", choices=["H1", "H2", "H3", "H4", "default"], default="H1")
ap.add_argument("--modes", nargs="+", choices=["repeat", "novel"], default=["repeat", "novel"])
ap.add_argument("--k-cand", type=int, default=K_CAND, help="K for the full scenario (re-rank candidates)")
ap.add_argument("--k-other", type=int, default=K_REC, help="K for all other scenarios")
ap.add_argument("--force", action="store_true", help="refit every scenario")
ap.add_argument("--refit", nargs="*", default=[], help="refit only these scenarios")
ap.add_argument("--seed", type=int, default=SEED, help="ALS seed (run_id suffix _s<seed> if != 42)")
ap.add_argument("--sub-seed", type=int, default=42, help="full_sub sample seed (run_id suffix _sub<seed> if != 42)")
args = ap.parse_args()

hp = dict(ALS_DEFAULT) if args.hp == "default" else {**hp_sets(), **extra_hp_sets()}[args.hp]
hp_set = None if args.hp == "default" else args.hp
P, phase = PATHS.processed / args.phase, args.phase
spark = get_spark("06_train_scenarios")
rd = lambda n: spark.read.parquet(str(P / n))
users, items, tgt, tp = rd("users"), rd("items"), rd("targets"), rd("train_pairs")
n_users, n_items = users.count(), items.count()

for sc in args.scenarios:
    w, binary, pcol, fb_col = SCEN[sc]
    sub_seed = args.sub_seed if sc == "full_sub" else None
    rid = (hp_run_id(hp, w) + ("_bin" if binary else "")
           + (("_sub" if sub_seed == 42 else f"_sub{sub_seed}") if sc == "full_sub" else "")
           + ("" if args.seed == SEED else f"_s{args.seed}"))
    mdir = PATHS.models / phase / rid
    k = args.k_cand if sc == "full" else args.k_other
    meta = dict(phase=phase, scenario=sc, run_id=rid, hp_set=hp_set, **hp, w=w, seed=args.seed, sub_seed=sub_seed)
    model = None
    if args.force or sc in args.refit or not (mdir / "item_factors").exists():
        src = tp
        if sc == "full_sub":  # materialise once so every hp_set / re-count sees the same sample
            sub_path = P / ("full_sub_pairs" if sub_seed == 42 else f"full_sub_pairs_s{sub_seed}")
            if not sub_path.exists():
                ia.full_sub_pairs(tp, users, seed=sub_seed).write.mode("overwrite").parquet(str(sub_path))
            src = spark.read.parquet(str(sub_path))
        ratings = ia.als_input(src, users, items, w, binary)
        with step(f"fit_{rid}", spark, **meta) as st:
            st["rows_in"] = ratings.count()
            model = fit_als(spark, ratings, {**hp, "seed": args.seed})
            save_factors(model, mdir)
            st["out_path"] = mdir
            n_exp = (users.agg(F.sum("n_profile_org")).first()[0] if sc == "full_sub" else
                     tp.filter(F.col("n_org") > 0).count() if w == 0 else tp.count())
            check(f"{rid}", "fit_rows_in_eq_expected_pairs", st["rows_in"], st["rows_in"] == n_exp)
    uf, vf = spark.read.parquet(str(mdir / "user_factors")), spark.read.parquet(str(mdir / "item_factors"))
    nuf, nif = uf.count(), vf.count()
    check(rid, "n_user_factors_over_users", f"{nuf}/{n_users}", nuf <= n_users)
    check(rid, "n_item_factors_over_items", f"{nif}/{n_items}", nif <= n_items)
    if sc in ("full", "dw_0.5"):
        check(rid, "all_users_and_items_have_factors", f"{nuf}/{n_users},{nif}/{n_items}",
              nuf == n_users and nif == n_items)

    for mode in args.modes:
        novel = mode == "novel"
        rid_m = rid + mode_suffix(mode)
        name = f"{rid_m}"
        rdir = PATHS.recs / phase / rid_m
        with step(f"score_{rid_m}", spark, k=k, eval_mode=mode, **meta) as st:
            recs = topk_from_factors(spark, uf, vf, k, users, items, train_pairs=tp if novel else None,
                                     exclude_seen=novel)
            if novel:  # fallback users get the masked MostPop list as well
                fb = lambda missing: mostpop_novel_recs(spark, users.join(missing, "uid"), items, tp, k, fb_col)
            else:
                fb = mostpop_list(spark, items, k, fb_col)
            recs, n_fb = fill_missing_users(recs, users, fb)
            recs.write.mode("overwrite").parquet(str(rdir))
            st.update(out_path=rdir, rows_out=spark.read.parquet(str(rdir)).count(),
                      extra=dict(n_fallback_users=n_fb, fallback_col=fb_col, n_users=n_users))
        check(name, "n_fallback_users_le_1pct", n_fb, n_fb <= 0.01 * n_users)
        print(f"[{name}] rows_out={st['rows_out']} n_fallback_users={n_fb} ({100 * n_fb / n_users:.3f}%) "
              f"fallback list={fb_col}")
        recs = spark.read.parquet(str(rdir))
        check_recs(name, recs, k, n_users, train_pairs=tp if novel else None)
        if model is not None and not novel:
            with step(f"crosscheck_{rid}", spark, **meta):
                ov = crosscheck_with_spark(model, recs, users, items, 200)
            check(rid, "crosscheck_mean_top100_overlap_200_users", round(ov, 4), ov >= 0.99)
        official = phase == "test" and not novel and sc == "full" and args.hp == "H1" and args.seed == SEED
        aggs = evaluate_run(spark, recs, tgt, items, users, phase=phase, run_id=rid, scenario=sc, model="als",
                            profile_col=pcol, official=official, hyper=hp, w=w, eval_mode=mode, hp_set=hp_set,
                            n_recommendable=nif, seed=args.seed, sub_seed=sub_seed)
        for (t, v), a in aggs.items():
            print(f"[{name}] {t}/{v} n={a['n_users']} ndcg@10={a['ndcg@10']:.5f} recall@100={a['recall@100']:.5f} "
                  f"cov@100={a['coverage@100']:.5f} poplift@10={a['poplift@10']:.4f}", flush=True)
        if n_fb > 0:  # users that have factors only (population restricted via targets)
            fu = users.join(uf.select("u"), "u")
            aggs_f = evaluate_run(spark, recs.join(fu.select("uid"), "uid"), tgt.join(fu.select("uid"), "uid"),
                                  items, fu, phase=phase, run_id=rid + "_factoredonly", scenario=f"{sc}_factored_only",
                                  model="als", profile_col=pcol, official=False, hyper=hp, w=w, eval_mode=mode,
                                  hp_set=hp_set, n_recommendable=nif, seed=args.seed, sub_seed=sub_seed)
            for (t, v), a in aggs_f.items():
                print(f"[{name} factored_only] {t}/{v} n={a['n_users']} ndcg@10={a['ndcg@10']:.5f} "
                      f"poplift@10={a['poplift@10']:.4f}", flush=True)
    model = None
app_id = spark.sparkContext.applicationId
spark.stop()
log_event_summary(app_id)
