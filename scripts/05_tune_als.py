"""T7: ALS tuning on the val phase (Stage A grid, Stage B from the best A). Select by NDCG@10 (all), tie-break Recall@100."""
import json
import time

import pandas as pd

from fbloop import interactions as ia
from fbloop.als import fit_als
from fbloop.baselines import fill_missing_users, mostpop_list
from fbloop.config import ALS_GRID, ALS_STAGE_B, K_REC, PATHS
from fbloop.evalrun import evaluate_run
from fbloop.perf import step
from fbloop.recommend import topk_from_factors
from fbloop.results import run_id
from fbloop.spark import get_spark

phase, P = "val", PATHS.processed / "val"
spark = get_spark("05_tune_als")
rd = lambda n: spark.read.parquet(str(P / n))
users, items, tgt, tp = rd("users"), rd("items"), rd("targets"), rd("train_pairs")
fallback = mostpop_list(spark, items, K_REC, "pop")
ratings = ia.als_input(tp, users, items, 1.0).cache()
print("ratings rows", ratings.count())
csv = PATHS.results / "tables" / "tuning.csv"
done = pd.read_csv(csv) if csv.exists() else pd.DataFrame()
rows = done.to_dict("records")


def run_fit(hp, stage):
    rid = run_id("als", rank=hp["rank"], reg=float(hp["regParam"]), alpha=float(hp["alpha"]), it=hp["maxIter"], w=1.0)
    for r in rows:
        if r["run_id"] == rid:
            return r
    t0 = time.time()
    with step(f"tune_fit_{rid}", spark, phase=phase, **hp):
        model = fit_als(spark, ratings, hp)
        model.userFactors.count()
    fit_s = time.time() - t0
    uf, vf = model.userFactors.withColumnRenamed("id", "u"), model.itemFactors.withColumnRenamed("id", "i")
    out = PATHS.recs / phase / rid
    with step(f"tune_score_{rid}", spark, phase=phase, k=K_REC):
        recs, n_fb = fill_missing_users(topk_from_factors(spark, uf, vf, K_REC, users, items), users, fallback)
        recs.write.mode("overwrite").parquet(str(out))
    aggs = evaluate_run(spark, spark.read.parquet(str(out)), tgt, items, users, phase=phase, run_id=rid,
                        scenario="full", model="als", hyper=hp, w=1.0)
    a, o = aggs[("all", "clean")], aggs[("organic", "clean")]
    r = dict(run_id=rid, stage=stage, rank=hp["rank"], regParam=hp["regParam"], alpha=hp["alpha"], maxIter=hp["maxIter"],
             ndcg10_all=a["ndcg@10"], ndcg10_organic=o["ndcg@10"], recall100_all=a["recall@100"],
             coverage100=a["coverage@100"], arp10=a["arp@10"], poplift10=a["poplift@10"], fit_s=round(fit_s, 1),
             fallback_users=n_fb)
    rows.append(r)
    csv.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(csv, index=False)
    print(r, flush=True)
    return r


best = lambda rs: max(rs, key=lambda r: (round(r["ndcg10_all"], 12), r["recall100_all"]))
A = [run_fit(hp, "A") for hp in ALS_GRID]
bA = best(A)
base = dict(rank=bA["rank"], regParam=bA["regParam"], alpha=bA["alpha"], maxIter=bA["maxIter"])
B = [run_fit({**base, **ov}, "B") for ov in ALS_STAGE_B]
b = best(A + B)
hp = {k: b[k] for k in ("rank", "regParam", "alpha", "maxIter")}
hp["rank"], hp["maxIter"] = int(hp["rank"]), int(hp["maxIter"])
(PATHS.results / "best_als.json").write_text(json.dumps(hp, indent=1))
print("BEST", b["run_id"], hp)
app_id = spark.sparkContext.applicationId
spark.stop()
from fbloop.perf import log_event_summary
log_event_summary(app_id)
