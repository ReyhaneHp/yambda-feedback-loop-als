"""T2: splits.json and {val,test}/{train_pairs,users,items,targets} + checks."""
import argparse
import json
import logging
from dataclasses import asdict

from pyspark.sql import functions as F

from fbloop import interactions as ia
from fbloop.config import PATHS
from fbloop.perf import log_event_summary, step
from fbloop.spark import get_spark
from fbloop.split import compute_splits

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
ap = argparse.ArgumentParser()
ap.add_argument("--force", action="store_true")
args = ap.parse_args()

P = PATHS.processed
spark = get_spark("02_build_splits")
rep_path = P / "ingest_report.json"
rep = json.loads(rep_path.read_text())
splits = compute_splits(rep["max_ts"])
(P / "splits.json").write_text(json.dumps({k: asdict(v) for k, v in splits.items()}, indent=2))
lp = spark.read.parquet(str(P / "listen_plus"))
fb = spark.read.parquet(str(P / "feedback"))


def build(phase):
    s, d = splits[phase], P / phase
    if d.exists() and not args.force:
        return None
    w = lambda df, name: df.write.mode("overwrite").parquet(str(d / name))
    rd = lambda name: spark.read.parquet(str(d / name))
    with step(f"{phase}_pairs", spark, phase=phase) as st:
        raw = ia.listen_pairs(lp, s)
        removed = raw.join(ia.disliked_pairs(fb, s), ["uid", "item_id"], "left_semi")
        pairs = ia.train_pairs(lp, fb, s)
        users_idx, items_idx = ia.index_ids(pairs)
        w(pairs.join(users_idx, "uid").join(F.broadcast(items_idx), "item_id")
          .select("uid", "item_id", "u", "i", "n_org", "n_rec", "last_ts"), "train_pairs")
        st["out_path"] = d / "train_pairs"
    tp = rd("train_pairs")
    with step(f"{phase}_items_users_targets", spark, phase=phase) as st:
        users_idx = tp.select("uid", "u").distinct()
        items_idx = tp.select("item_id", "i").distinct()
        w(ia.item_stats(tp, items_idx), "items")
        items = rd("items")
        w(ia.user_stats(tp, users_idx, items), "users")
        w(ia.targets(lp, s, users_idx, tp), "targets")
        st["out_path"] = d

    users, items, tgt = rd("users"), rd("items"), rd("targets")
    r: dict = {"split": asdict(s)}
    lp_tr = lp.filter(F.col("ts") < s.train_end)
    ev_total = lp_tr.count()
    rm = removed.agg(F.count("*").alias("n"), F.coalesce(F.sum(F.col("n_org") + F.col("n_rec")), F.lit(0)).alias("ev")).first()
    a = tp.agg(F.count("*").alias("n"), F.sum(F.col("n_org") + F.col("n_rec")).alias("ev"), F.max("last_ts").alias("mx"),
               F.min("u").alias("umin"), F.max("u").alias("umax"), F.countDistinct("u").alias("nu"),
               F.min("i").alias("imin"), F.max("i").alias("imax"), F.countDistinct("i").alias("ni"),
               F.sum((F.col("n_org") == 0).cast("int")).alias("n_no_org")).first()
    r.update(n_pairs=a.n, n_users=a.nu, n_items=a.ni, n_disliked_pairs_removed=rm.n,
             n_listen_plus_train_events=ev_total, events_of_removed_pairs=rm.ev, pair_event_sum=a.ev,
             check_max_train_ts_lt_train_end=a.mx < s.train_end, max_train_ts=a.mx,
             check_u_contiguous=(a.umin, a.umax, a.nu) == (0, a.nu - 1, a.nu),
             check_i_contiguous=(a.imin, a.imax, a.ni) == (0, a.ni - 1, a.ni),
             check_event_sum=a.ev == ev_total - rm.ev)
    win = lp.filter((F.col("ts") >= s.target_start) & (F.col("ts") < s.target_end)).agg(
        F.min("ts").alias("mn"), F.max("ts").alias("mx"), F.count("*").alias("n")).first()
    r.update(target_window_events_all_users=win.n, target_ts_min=win.mn, target_ts_max=win.mx,
             check_target_ts_in_window=s.target_start <= win.mn and win.mx < s.target_end,
             check_target_uids_subset=tgt.join(users, "uid", "left_anti").count() == 0)
    it = items.agg(F.sum("pop").alias("tot"), F.max("pop").alias("mx"),
                   F.sum(F.when(F.col("is_head"), F.col("pop")).otherwise(0)).alias("head"),
                   F.sum(F.col("is_head").cast("int")).alias("n_head")).first()
    r.update(head_pop_mass=it["head"] / it.tot, n_head_items=it.n_head,
             head_mass_upper_bound=0.2 + it.mx / it.tot,
             check_head_mass=0.2 <= it["head"] / it.tot <= 0.2 + it.mx / it.tot)
    # section 12 items 7-9
    t = tgt.join(items.select("item_id", F.lit(1).alias("_c")), "item_id", "left")
    ta = t.agg(F.countDistinct("uid").alias("nu"), F.count("*").alias("np"), F.sum("n_ev").alias("nev"),
               F.sum(F.col("in_train").cast("int")).alias("in_train"),
               F.sum(F.col("_c").isNull().cast("int")).alias("not_cat"),
               F.sum(F.when(F.col("in_train"), F.col("n_ev")).otherwise(0)).alias("ev_in_train")).first()
    to = t.filter("is_org").agg(F.countDistinct("uid").alias("nu"), F.count("*").alias("np"),
                                F.sum(F.col("in_train").cast("int")).alias("in_train")).first()
    r.update(s12_7=dict(n_users_target=ta.nu, n_users_organic_target=to.nu, n_target_pairs=ta.np,
                        n_target_events=ta.nev, n_organic_target_pairs=to.np,
                        share_pairs_in_train=ta.in_train / ta.np, share_events_in_train=ta.ev_in_train / ta.nev,
                        share_organic_pairs_in_train=to.in_train / to.np, share_pairs_not_in_catalog=ta.not_cat / ta.np))
    q = [0.0, .1, .25, .5, .75, .9, .99, 1.0]
    sizes = tp.withColumn("n", F.col("n_org") + F.col("n_rec"))
    r.update(s12_8=dict(n_pairs=a.n, pair_count_quantiles=dict(zip(map(str, q), sizes.stat.approxQuantile("n", q, 0.001))),
                        share_pairs_zero_organic=a.n_no_org / a.n),
             s12_9=dict(n_users_zero_organic_pairs=users.filter("n_profile_org = 0").count()))
    return r


for phase in ("val", "test"):
    r = build(phase)
    if r is None:
        continue
    rep[f"phase_{phase}"] = r
    rep_path.write_text(json.dumps(rep, indent=2, default=str))
    print(phase, json.dumps(r, indent=2, default=str))

app_id = spark.sparkContext.applicationId
spark.stop()
log_event_summary(app_id)
