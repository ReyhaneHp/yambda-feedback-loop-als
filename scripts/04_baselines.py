"""T5: Random / MostPop / MostPop-org (repeat + novel) and Recency (repeat) baselines."""
import argparse

from fbloop import baselines as bl
from fbloop.config import K_REC, PATHS, SEED
from fbloop.evalrun import check_recs, evaluate_run, mode_suffix
from fbloop.perf import check, log_event_summary, step
from fbloop.spark import get_spark

ap = argparse.ArgumentParser()
ap.add_argument("--phases", nargs="+", default=["test"])
args = ap.parse_args()
P = PATHS.processed
spark = get_spark("04_baselines")

for phase in args.phases:
    rd = lambda n: spark.read.parquet(str(P / phase / n))
    users, items, tgt, tp = rd("users"), rd("items"), rd("targets"), rd("train_pairs")
    n_users, n_items = users.count(), items.count()
    gens = {
        "random": {"repeat": lambda: bl.random_recs(spark, users, items, K_REC, SEED),
                   "novel": lambda: bl.random_recs(spark, users, items, K_REC, SEED, train_pairs=tp)},
        "mostpop": {"repeat": lambda: bl.mostpop_recs(spark, users, items, K_REC, "pop"),
                    "novel": lambda: bl.mostpop_novel_recs(spark, users, items, tp, K_REC, "pop")},
        "mostpop_org": {"repeat": lambda: bl.mostpop_recs(spark, users, items, K_REC, "pop_org"),
                        "novel": lambda: bl.mostpop_novel_recs(spark, users, items, tp, K_REC, "pop_org")},
        "recency": {"repeat": lambda: bl.recency_recs(spark, tp, users, items, K_REC)},
    }
    for run, modes in gens.items():
        for mode, gen in modes.items():
            novel = mode == "novel"
            out = PATHS.recs / phase / (run + mode_suffix(mode))
            name = f"{phase}/{run}/{mode}"
            with step(f"recs_{phase}_{run}{mode_suffix(mode)}", spark, phase=phase, eval_mode=mode) as st:
                gen().write.mode("overwrite").parquet(str(out))
                st["out_path"] = out
            recs = spark.read.parquet(str(out))
            check_recs(name, recs, K_REC, n_users, train_pairs=tp if novel else None, monotone=run != "random")
            aggs = evaluate_run(spark, recs, tgt, items, users, phase=phase, run_id=run, scenario=run, model=run,
                                official=(phase == "test" and run in ("random", "mostpop")), eval_mode=mode)
            a = aggs[("all", "clean")]
            if run.startswith("mostpop") and not novel:
                check(name, "coverage@100_eq_100_over_I", a["coverage@100"],
                      abs(a["coverage@100"] - K_REC / n_items) < 1e-9)
            print(f"[{name}] ndcg@10(all)={a['ndcg@10']:.5f} cov@100={a['coverage@100']:.6f} "
                  f"poplift@10={a['poplift@10']:.4f} n={a['n_users']}"
                  + (f" official ndcg@10={aggs[('all', 'official')]['ndcg@10']:.5f}" if ("all", "official") in aggs else ""))
app_id = spark.sparkContext.applicationId
spark.stop()
log_event_summary(app_id)
