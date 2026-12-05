# Logs

Raw console logs from the runs, kept for provenance and debugging. They are not needed to read the results; start with [`../results/SUMMARY.md`](../results/SUMMARY.md) and the tables in [`../results/tables/`](../results/tables/).

| Log | What it covers |
|---|---|
| `03_rq1_audit.out` | RQ1 data audit |
| `04_baselines_test.out` | Random / MostPop / Recency baselines |
| `06_train_scenarios_test_H1/H2.out` | ALS scenarios on the test phase |
| `06_test_H1_seed43/44.out` | Seed robustness |
| `06_test_H1_sub43.out` | `full_sub` sample robustness |
| `06_test_H3/H4.out` | Hyper-parameter alternatives |
| `07_rerank_test.out` | Popularity-penalty re-ranking |
| `09_topk_timing.out` | `mapInPandas` vs Spark built-in top-K timing |
| `tune.out`, `scen.out`, `rerank.out`, `run_robust.out` | Earlier tuning/scenario/robustness runs |

These files are generated artifacts. If the repo needs to stay small, they can be moved to `results/logs/` or removed after the final report; the CSV/JSONL results are the source of truth.
