"""REVIEW_2 c.3: time Spark's recommendForUserSubset vs our mapInPandas top-100 on the H1 Full model (all test users)."""
import argparse

import pandas as pd
from pyspark.ml.recommendation import ALSModel
from pyspark.sql import functions as F

from fbloop.config import PATHS
from fbloop.perf import log_event_summary, step
from fbloop.recommend import topk_from_factors
from fbloop.results import hp_run_id, hp_sets
from fbloop.spark import get_spark

ap = argparse.ArgumentParser()
ap.add_argument("--k", type=int, default=100)
args = ap.parse_args()
K = args.k
hp = hp_sets()["H1"]
rid = hp_run_id(hp, 1.0)
P, mdir = PATHS.processed / "test", PATHS.models / "test" / rid
spark = get_spark("09_topk_timing")
users, items = spark.read.parquet(str(P / "users")), spark.read.parquet(str(P / "items"))
uf = spark.read.parquet(str(mdir / "user_factors"))
vf = spark.read.parquet(str(mdir / "item_factors"))
# rebuild the fitted ALSModel from the persisted factors (private[ml] ctor is reachable through py4j)
jm = spark.sparkContext._jvm.org.apache.spark.ml.recommendation.ALSModel(
    "als_timing", int(hp["rank"]), uf.withColumnRenamed("u", "id")._jdf, vf.withColumnRenamed("i", "id")._jdf)
jm.setUserCol("u").setItemCol("i").setColdStartStrategy("drop")
model = ALSModel(jm)
tmp = PATHS.root / "data/tmp_topk_timing"
sub_all = uf.select("u").join(users.select("u"), "u")
n_all = sub_all.count()
rows = []


def rec(method, n, wall, ok=True, note=""):
    rows.append(dict(method=method, n_users=n, k=K, rank=int(hp["rank"]), wall_s=round(wall, 2), ok=ok, note=note))


# our mapInPandas top-K (same session, same model, writes parquet like the Spark variant)
name = f"timing_mapInPandas_n{n_all}_k{K}"
with step(name, spark, method="mapInPandas", n_users=n_all, k=K, rank=hp["rank"]) as st:
    topk_from_factors(spark, uf, vf, K, users, items).write.mode("overwrite").parquet(str(tmp / "ours"))
    st["out_path"] = tmp / "ours"
rec("mapInPandas_numpy", n_all, st_wall := __import__("json").loads(
    open(PATHS.results / "runs.jsonl").readlines()[-1])["wall_s"])
step_names = {"mapInPandas_numpy": name}

# Spark recommendForUserSubset: default settings, then retries with smaller blocks / more partitions, then fewer users
attempts = [("default", 4096, 16, n_all), ("blockSize1024_part64", 1024, 64, n_all)]
done = False
for label, bs, parts, n in attempts + [(f"half_{d}", 1024, 64, n_all // d) for d in (2, 4, 8, 16)]:
    spark.conf.set("spark.sql.shuffle.partitions", str(parts))
    jm.setBlockSize(bs)
    sub = sub_all.orderBy("u").limit(n) if n < n_all else sub_all
    sname = f"timing_recommendForUserSubset_{label}_n{n}_k{K}"
    try:
        with step(sname, spark, method="recommendForUserSubset", n_users=n, k=K, rank=hp["rank"], setting=label) as st:
            model.recommendForUserSubset(sub, K).write.mode("overwrite").parquet(str(tmp / "spark"))
            st["out_path"] = tmp / "spark"
        wall = __import__("json").loads(open(PATHS.results / "runs.jsonl").readlines()[-1])["wall_s"]
        rec("recommendForUserSubset", n, wall, True, label)
        step_names.setdefault("recommendForUserSubset", sname)
        done = True
        break
    except Exception as e:  # OOM etc.: record and retry with a gentler setting
        wall = __import__("json").loads(open(PATHS.results / "runs.jsonl").readlines()[-1])["wall_s"]
        rec("recommendForUserSubset", n, wall, False, f"{label}: {type(e).__name__}: {str(e)[:120]}")
        step_names[f"fail_{label}"] = sname
app_id = spark.sparkContext.applicationId
spark.stop()
ev = log_event_summary(app_id).set_index("step")
out = pd.DataFrame(rows)
sn = {}
for r in out.itertuples():
    key = name if r.method == "mapInPandas_numpy" else f"timing_recommendForUserSubset_{r.note.split(':')[0]}_n{r.n_users}_k{K}"
    sn[r.Index] = int(ev.loc[key, "shuffle_write_bytes"]) if key in ev.index else None
out["shuffle_bytes"] = pd.Series(sn)
out = out[["method", "n_users", "k", "rank", "wall_s", "shuffle_bytes", "ok", "note"]]
(PATHS.results / "tables").mkdir(exist_ok=True)
out.to_csv(PATHS.results / "tables" / "topk_timing.csv", index=False)
print(out.to_string())
import shutil
shutil.rmtree(tmp, ignore_errors=True)
