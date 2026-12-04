# CHANGES v2: spec addendum after REVIEW_1 (2026-12-04)

This file extends `ARCHITECTURE.md`. Where the two disagree, this file wins. Background is in `docs/REVIEW_1.md`.
Every change below is in scope. Implement them in the order listed.

## 1. Bug fixes

- **B1** (`metrics.py`): restrict `fillna(0.0)` to the aggregate columns. Compute `poplift_input` only over users whose `profile_col` is non-null: both the numerator ARP and the denominator are averaged over those users. Add two toy-test users: one with a null `arp_profile_org`, and one with targets but no recs.
- **B2** (`06_train_scenarios.py`): the fallback list is MostPop by `pop_org` for scenarios `organic` and `full_sub`, and by `pop` for all others. Log `n_fallback_users` in runs.jsonl. Keep the existing `organic_factored_only` reporting, and add the same for `full_sub`.
- **B3** (`audit.py`): `rq1_overlap.csv` gains `spearman_both_gt0`, `spearman_nall_ge10`, `spearman_top10k`. The existing union value is kept.
- **B4**: every acceptance/CHECK value is also appended to `results/checks.jsonl`, as `{script, step, check, value, pass}`. This includes crosscheck overlap, unique-item checks, monotone scores and fallback counts. Run every script with `2>&1 | tee logs/<script>_<phase>.out`.
- **B5**: guard `metrics.csv` read-modify-write with `fcntl.flock` on `results/.metrics.lock`. Still run Spark scripts strictly one at a time.

## 2. New evaluation dimension: `eval_mode` ∈ {repeat, novel}

- `metrics.csv` gains a column `eval_mode`. Backfill existing rows with `repeat`.
- **repeat**: the current behaviour. Seen items stay as candidates and as targets.
- **novel**: discovery evaluation.
  - **Candidates.** Mask every item in the user's Full-phase `train_pairs` profile P_u, whatever the scenario (the user has heard them). Do this at scoring time in `recommend.topk_from_factors(..., exclude_seen=True)`. Join a per-user `collect_list(i)` of train pairs onto the user-factor rows, and set `S[row, seen] = -inf` before argpartition.
  - **Targets.** Keep only rows with `in_train = false`. Evaluate users with at least one novel target for that target type.
  - **Bias metrics** (ARP, APLT, PopLift, Coverage, Gini) are computed on the novel lists.
- Store novel recs under `data/recs/{phase}/{run_id}__novel/`. K = 500 for `full` (re-rank candidates), 100 otherwise.
- **MostPop / MostPop-org novel:** treat popularity as rank-1 factors (user factor = 1, item factor = pop or pop_org) and reuse the same masked scorer. Ties break by item index.
- **Random novel:** sample from I \ P_u.
- **Re-rank novel:** run the §9 re-rank on the Full novel top-500.

## 3. New target: `rec`

- `target ∈ {all, organic, rec}`. `rec` = target rows with `n_ev > n_ev_org`, meaning at least one rec-driven Listen+ in the window. An item can be in both organic and rec.
- Evaluate users with at least one rec target.
- Per-user output must include all three targets, so that paired analysis is possible.

## 4. New baseline: `recency` (repeat mode only)

For each user, take the top-100 train pairs ordered by `last_ts` desc (tie-break `n_org+n_rec` desc, then item_id). Pad with MostPop when the user has fewer than 100 pairs. It shows how much of all-target accuracy is pure replay, and is reported as context, not as a competitor.

## 5. New scenario: `full_sub` (volume-matched control)

- For each user, sample `k_u = #pairs with n_org > 0` pairs uniformly from all of that user's Full train pairs. Use `row_number() over (partition by uid order by rand(42)) <= k_u`.
- Use the Full rating: w = 1, `log1p(n_org+n_rec)`.
- Users with k_u = 0 get no factors and use the `pop_org` fallback, exactly as in `organic`.
- Interpretation: `organic` vs `full_sub` is the effect of contamination at equal per-user data volume. `full` vs `full_sub` is the effect of volume.

## 6. Runs to produce (test phase; one Spark job at a time)

| What | Hyperparameter settings | eval_mode | targets |
|---|---|---|---|
| random, mostpop, mostpop_org | — | repeat, novel | all, organic, rec |
| recency | — | repeat | all, organic, rec |
| full, dw_0.5, organic, full_sub | **H1** = `results/best_als.json` (val-best by NDCG@10); **H2** = best α=10 setting from `results/tables/tuning.csv` (skip if H1 has α=10) | repeat, novel | all, organic, rec |
| rerank λ ∈ {0.25, 0.5, 1.0} | from Full under H1 and H2 | repeat, novel | all, organic, rec |

- run_id must encode the setting: the existing `run_id()` naming already includes rank/reg/alpha/iter.
- Add a column `hp_set` ∈ {H1, H2}, empty for baselines.
- Also add the `organic_factored_only` and `full_sub_factored_only` rows.
- The "official" variant is needed only for the paper sanity check: full H1, mostpop, random; repeat mode, target all.

## 7. T10 report (`scripts/08_report.py`, `plots.py`)

Inputs: `metrics.csv`, `results/per_user/**`, `runs.jsonl`, `checks.jsonl`, `tuning.csv`.

### Tables (`results/tables/`)
- `main_{eval_mode}_{target}.csv`: rows = scenarios. Columns:
  - ndcg@10, recall@10, recall@100, coverage@100, coverage_recommendable@100
  - arp@10, head_share@10 (= 1 − aplt@10), poplift@10, poplift_input@10, n_users
  - `coverage_recommendable` = |∪R| / |items with a factor in that model|. For baselines it equals coverage.
- `sanity_vs_paper.csv`.
- `tuning_frontier.csv`: tuning.csv plus poplift and coverage. This is the accuracy–bias trade-off across hyperparameters.
- `paired_org_vs_rec.csv`: users with both organic and rec targets, per model, repeat and novel. Columns:
  - mean ndcg@10 on organic, mean ndcg@10 on rec
  - mean difference, with a 95 % paired-bootstrap CI (1,000 resamples, seed 42)
- `delta_vs_full.csv`: for each scenario/rerank vs Full (same hp_set, eval_mode, target):
  - Δndcg@10 with a paired-bootstrap 95 % CI over users
  - Δpoplift@10 with a bootstrap CI. Resample users, then recompute the group-level PopLift = mean ARP@10 / mean profile ARP − 1 on the resample.
- `rq1_user_level.csv`: per user with ≥ 5 organic and ≥ 5 rec Listen+ events in the test-phase train window: head share and mean phi of organic vs rec events. Report the paired median difference with a bootstrap CI and the n of users. This decides whether the pooled RQ1 gap is behavioural or compositional.
- `perf.csv`: stage × {wall_s, rows_in/out, out_bytes, shuffle bytes, spill} from runs.jsonl.

### Figures (`figures/`)
- `pareto_{eval_mode}_{target}.png`: x = PopLift@10 (lower is better), y = NDCG@10. One point per scenario/rerank, marker by hp_set. Pareto-optimal points connected. Main panels: (novel, all), (novel, organic), (repeat, all).
- `tuning_frontier.png`: NDCG@10 vs PopLift@10 over the tuning fits.
- `paired_org_vs_rec.png`.
- `perf_stages.png`: horizontal bars of wall time per stage.

### Summary
Write `results/SUMMARY.md`: key numbers per research question, plain English, at most about 60 lines, every number traceable to a table.
