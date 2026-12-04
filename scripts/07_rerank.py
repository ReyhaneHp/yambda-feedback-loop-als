"""T9: popularity re-ranking of the Full top-500 candidates (repeat and novel), for every hp_set."""
import argparse

from pyspark.sql import functions as F

from fbloop.config import K_REC, PATHS, RERANK_LAMBDAS
from fbloop.evalrun import check_recs, evaluate_run, mode_suffix
from fbloop.perf import check, log_event_summary, step
from fbloop.rerank import rerank
from fbloop.results import hp_run_id, hp_sets, read_metrics
from fbloop.spark import get_spark

ap = argparse.ArgumentParser()
ap.add_argument("--hp", nargs="+", default=list(hp_sets()))
ap.add_argument("--lams", nargs="+", type=float, default=list(RERANK_LAMBDAS))
ap.add_argument("--modes", nargs="+", default=["repeat", "novel"])
args = ap.parse_args()
P, phase = PATHS.processed / "test", "test"
spark = get_spark("07_rerank")
rd = lambda n: spark.read.parquet(str(P / n))
users, items, tgt, tp = rd("users"), rd("items"), rd("targets"), rd("train_pairs")
n_users = users.count()
HP = hp_sets()

for hp_set in args.hp:
    hp = HP[hp_set]
    full_id = hp_run_id(hp, 1.0)
    for mode in args.modes:
        sfx = mode_suffix(mode)
        cands = spark.read.parquet(str(PATHS.recs / phase / (full_id + sfx))).cache()
        name = f"{hp_set}/{mode}"
        with step(f"rerank_lam0_check_{hp_set}{sfx}", spark):  # lambda = 0 reproduces Full@100 exactly
            r0 = rerank(cands, items, 0.0, K_REC)
            base = cands.filter(F.col("rank") <= K_REC).select("uid", "item_id", "rank")
            diff = (base.exceptAll(r0.select("uid", "item_id", "rank")).count()
                    + r0.select("uid", "item_id", "rank").exceptAll(base).count())
        check(f"rerank/{name}", f"lam0_reproduces_full@{K_REC}_differing_rows", diff, diff == 0)
        arps = {}
        for lam in args.lams:
            rid = hp_run_id(hp, 1.0, lam=float(lam))
            out = PATHS.recs / phase / (rid + sfx)
            with step(f"rerank_{rid}{sfx}", spark, lam=lam, hp_set=hp_set, eval_mode=mode) as st:
                rerank(cands, items, lam, K_REC).write.mode("overwrite").parquet(str(out))
                st["out_path"] = out
            recs = spark.read.parquet(str(out))
            check_recs(f"rerank/{name}/lam{lam:g}", recs, K_REC, n_users, train_pairs=tp if mode == "novel" else None)
            aggs = evaluate_run(spark, recs, tgt, items, users, phase=phase, run_id=rid, scenario=f"rerank_{lam:g}",
                                model="als_rerank", official=False, hyper=hp, w=1.0, lam=float(lam), eval_mode=mode,
                                hp_set=hp_set)
            a = aggs[("all", "clean")]
            arps[lam] = a["arp@10"]
            print(f"[{name} lam={lam}] ndcg@10={a['ndcg@10']:.5f} arp@10={a['arp@10']:.6f} "
                  f"cov@100={a['coverage@100']:.5f} poplift@10={a['poplift@10']:.4f} n={a['n_users']}", flush=True)
        m = read_metrics()
        full_arp = float(m[(m.phase == phase) & (m.run_id == full_id) & (m.eval_mode == mode) & (m.target == "all")
                           & (m.variant == "clean") & (m.metric == "arp") & (m.k == 10)].value.iloc[0])
        m = read_metrics()  # all stored lambdas (earlier runs included) so the check spans the whole grid
        rr = m[(m.phase == phase) & (m.eval_mode == mode) & (m.model == "als_rerank") & (m.hp_set == hp_set)
               & (m.target == "all") & (m.variant == "clean") & (m.metric == "arp") & (m.k == 10)].sort_values("lam")
        seq = [full_arp] + rr.value.tolist()
        check(f"rerank/{name}", "arp@10_non_increasing_in_lambda", [round(x, 6) for x in seq],
              all(a >= b for a, b in zip(seq, seq[1:])))
        cands.unpersist()
app_id = spark.sparkContext.applicationId
spark.stop()
log_event_summary(app_id)
