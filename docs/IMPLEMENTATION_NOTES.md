# Implementation notes (deviations from ARCHITECTURE.md)

- **max_ts is inclusive at 26,000,000.** The data's max timestamp equals `OFFICIAL_LAST_TS`, so the checks in
  sections 3.1 / 11-T1 ("max_ts < 26,000,000") were relaxed to `<=`. The test split uses
  `target_end = max_ts + 1` (exclusive), i.e. window `[25,913,600, 26,000,000]`, matching the official `ts >= TEST_TS`.
- **Event log format.** Spark 4.3 writes a rolling, zstd-compressed v2 event log directory
  (`logs/spark-events/eventlog_v2_<app_id>/events_*.zstd`). `perf.summarize_event_log` reads that layout (and plain files);
  `perf.log_event_summary(app_id)` appends the result to runs.jsonl after `spark.stop()`.
- **Spearman without scipy.** Computed as Pearson on average ranks (scipy is not installed).
- **Users.** Only 9,208 (test) / 9,207 (val) of the 10,000 uids have a Listen+ pair before train end; `users` (and so the
  evaluation population) is restricted to them as specified in section 3.7.
- **RQ1 definitions chosen where the spec is ambiguous.** Head set for `head_share` = 20 % popularity-mass head from the
  all-events counts of the same event type; `mean_item_pop` = event-weighted mean of the item's all-events count of that
  event type. `rq1_targets.csv` covers both val and test phases.
- **Phase checks / section 12 items 7-9** are stored under `phase_val` / `phase_test` in `ingest_report.json`
  (re-running `01_ingest.py --force` overwrites that file; re-run `02_build_splits.py --force` afterwards).
- **metrics.evaluate minimal fix (T5).** `targets.filter("is_org = 1")` failed on the real boolean `is_org` column; now
  `filter(F.col("is_org").cast("boolean"))` (works for both the toy int and the real bool).
- **`evalrun.py` (new helper).** `evaluate_run` computes clean (all, organic) + optional official (all) metrics, writes rows
  via `results.write_metrics` (first removing earlier rows of the same phase/run_id so re-runs don't duplicate) and
  per-user metrics (uid, target, ndcg@10, recall@10, recall@100, arp@10, aplt@10) to `results/per_user/{phase}/{run_id}.parquet`.
  Metric rows store `metric` (e.g. `ndcg`) and `k` (10/100) separately.
- **Scenario script (T6).** MostPop fallback for users without factors uses plain `pop` (top-K_CAND) for every scenario. `--k-cand`
  applies to all scenarios. Crosscheck runs only when the model was fitted in the same run (Full). Scoring uses argpartition in
  16-row chunks inside each 128-user block to bound worker memory. Item factors are collected on the driver with `toArrow()`.
- **T7 tuning (`05_tune_als.py`).** Fits on val; top-100 recs only (tuning recs in `data/recs/val/<run_id>`, ~100 MB total, no factors persisted, no disk issue). Users without factors get the MostPop fallback (0 in all fits). `tuning.csv` is resumable (skips fits already in it). Best = Stage-B rank-128 fit (reg 0.1, alpha 1.0) -> `results/best_als.json`. fit_s = fit + userFactors materialisation wall time.
- **T8 additions.** `06_train_scenarios.py` prints the row-count check (`rows_in` vs pairs, n_org>0 pairs for w=0) and, when fallback users exist, also evaluates the subset of users with factors (targets and recs restricted to them) as scenario `<sc>_factored_only` (run_id suffix `_factoredonly`). Organic fallback is 416 users (4.5 %), above the 1 % flag; both variants reported. `evalrun.evaluate_run` gained an optional `lam` argument (stored in the `lam` column).
- **T9 re-rank (`rerank.py`, `07_rerank.py`).** Per §9 on Full(best) test top-500; re-ranks all users (no special case for MostPop-fallback users; there are none for Full). Metric rows: scenario `rerank_<lam>`, model `als_rerank`, clean variant only (no official). lam=0 check compares (uid,item_id,rank) sets of Full@100 exactly; ARP@10 monotonicity checked against Full's stored ARP@10.

## CHANGES_v2 implementation notes (2026-12-04)

- **B1** `metrics.evaluate`: `fillna(0.0)` only on aggregate columns; poplift / poplift_input use numerator and denominator over users with a non-null profile. New toy tests (null `arp_profile_org`, user with targets but no recs, novel and rec targets). Val tuning rows were NOT recomputed (the bug only affects `poplift_input` of the organic scenario).
- **B2** fallback list: `pop_org` for `organic` and `full_sub`, `pop` otherwise; in novel mode the fallback is the masked MostPop scorer (so no seen item is ever recommended). `n_fallback_users` is stored in runs.jsonl (`extra`) for every score step. The check `n_fallback_users_le_1pct` is a flag per section 5: it FAILs by design for organic and full_sub (416 users, 4.5 %).
- **B3** `rq1_overlap.csv` has `spearman_both_gt0`, `spearman_nall_ge10`, `spearman_top10k` (plus item counts).
- **B4** `perf.check()` appends `{script, step, check, value, pass}` to `results/checks.jsonl`. Logs: `logs/<script>_<phase>[_H1|_H2].out`. Section 2 (`02_build_splits`) checks were not re-run; `08_report.py` copies the `check_*` booleans of `ingest_report.json` into checks.jsonl once. Spark-vs-numpy crosscheck is run for every freshly fitted model in repeat mode (H1 full was refitted for this; organic/dw/full_sub H1 reused saved factors, so no crosscheck for them).
- **B5** `results.replace_metrics` (flock on `results/.metrics.lock`, atomic replace). It drops rows with the same (phase, run_id, eval_mode) and appends. Old files without `eval_mode`/`hp_set` are upgraded on read (`repeat`, empty).
- **Novel mode**: `topk_from_factors(..., train_pairs=, exclude_seen=True)` joins `collect_list(i)` onto user rows and masks inside the mapInPandas batch. `exact_ties=True` (baselines) breaks ties by item index. MostPop novel uses rank-1 factors. Random novel samples from I \ P_u. recs in `data/recs/test/<run_id>__novel`, per-user metrics in `results/per_user/test/<run_id>__novel.parquet`; metric rows keep the same `run_id` and carry `eval_mode`.
- **K**: 500 for `full` (both modes), 100 for every other scenario/baseline (metrics only use rank <= 100).
- **`rec` target** = n_ev > n_ev_org. Per-user parquet has all three targets and `arp_profile` (needed for the PopLift bootstrap).
- **`coverage_recommendable@k`** = |union R| / n item factors of the model (baselines: equals coverage; computed in report).
- **`full_sub`**: sample materialised once in `data/processed/test/full_sub_pairs` (so H1 and H2 share the same sample); run_id suffix `_sub`; poplift_input profile = `arp_profile` (a uniform subsample has the same expected profile ARP as the full profile).
- **H2** = best alpha=10 fit in tuning.csv = rank 64, reg 1.0 (val NDCG@10 0.0381). The old default-HP test run (`als_r64_reg0.1_a10_it10_w1`) is left in metrics.csv without hp_set and is excluded from the report.
- **Official variant**: only for full H1, random and mostpop (repeat, target all).
- **Recency** baseline: `baselines.recency_recs` (repeat only).
- **Report**: `scripts/08_report.py` (pandas, no Spark). `delta_vs_full.csv` has a `ref` column; organic vs full_sub rows are extra (`ref=full_sub`). `*_factored_only` rows are compared with the reference on the same users. Bootstrap: 1,000 resamples, seed 42, shared resample indices per user-set size. `rq1_user_level.csv` is event-weighted from test `train_pairs` (n_org, n_rec per pair), users with >= 5 organic and >= 5 rec Listen+ events.

## REVIEW_2 (c) items 2-3 additions (2026-12-04)

- **06 CLI**: `--seed` (ALS seed; rows carry `seed`, run_id suffix `_s<seed>` when != 42), `--sub-seed` (full_sub sample seed; run_id suffix `_sub<seed>` when != 42, sample at `data/processed/test/full_sub_pairs_s43`), `--hp H3|H4`. Official variant only for the seed-42 H1 full run. `evalrun.evaluate_run` gained `seed`/`sub_seed`.
- **metrics.csv** has a new `sub_seed` column (after `seed`): 42 for full_sub rows (incl. factored_only; backfilled), 43 for `_sub43`, empty elsewhere.
- **H3** = rank 64, reg 0.1, alpha 40; **H4** = rank 128, reg 0.1, alpha 10 (`results.extra_hp_sets()`, kept out of `hp_sets()` so 07/08 defaults are unchanged). Full only, K=100 (`--k-cand 100`), both modes, no rerank.
- **07 CLI**: `--lams` (default = config grid). The ARP@10 monotonicity check now spans all stored lambdas of that hp_set. Run with `--hp H1 --lams 2 4`.
- **`scripts/09_topk_timing.py`**: rebuilds the H1 Full ALSModel from persisted factors via the JVM constructor, times `recommendForUserSubset` (all 9,208 users, k=100) vs our mapInPandas top-100 in one session, both writing parquet; output `results/tables/topk_timing.csv` (shuffle_bytes = shuffle write from the event log).
