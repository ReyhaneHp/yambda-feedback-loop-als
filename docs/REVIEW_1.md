# REVIEW 1: correctness and science check of T0–T6 (2026-12-04)

Scope: ingest, splits, pairs, targets, RQ1 audit, metrics, baselines, ALS Full (default HPs) with top-K scoring, test phase.
I also skimmed the in-flight `05_tune_als.py`, `07_rerank.py` and `rerank.py`.
Method: I read all of the code. I re-computed every ALS-Full test metric independently in pandas from the saved recs, targets, items and users, without Spark. Every value matches `metrics.csv` to 6 decimals: NDCG, Recall, ARP, APLT, Coverage, Gini and PopLift, for both targets. I ran extra diagnostics on small files only. One diagnostic used a 1,000-user sample of `train_pairs`.

---

## (a) Bugs

| # | Where | Severity | Problem | Fix |
|---|---|---|---|---|
| B1 | `src/fbloop/metrics.py:73` (`.fillna(0.0)`), used at `:98` | **Medium** | `fillna(0.0)` covers every numeric column, so `arp_profile_org` also becomes 0 for users with no organic train pair. That biases `ARP_prof_org` down and inflates `poplift_input@10` for the **Organic** scenario (the RQ2 "amplifies beyond its own input" number). Test phase, target=all: 136 of 4,599 evaluated users have no organic profile. ARP_prof_org is 0.04261 with the zeros vs 0.04390 without them, an error of about +0.07 absolute in PL_input at ARP@10 ≈ 0.10. The toy test misses this because every toy user has `arp_profile_org = .2`. | Restrict the fill to the aggregate columns: `.fillna(0.0, subset=[f"{p}{k}" for k in ks for p in ("dcg","h","phisum","tail")])`. Compute PL_input on the users that have that profile: `num = avg(when(col(profile_col).isNotNull(), col("arp@k0")))`, `den = avg(profile_col)`. Add one toy user with a null `arp_profile_org` and one with targets but no recs. |
| B2 | `scripts/06_train_scenarios.py:35,58` | **Medium** (conceptual contamination + §5 flag not raised) | The Organic scenario's fallback list is MostPop by `pop`, which counts rec-driven pairs. 416 users (4.5 %) have no organic pair. That is above the 1 % threshold in §5, and §13 asks for extra reporting in that case. Of the evaluated users, 136/4,599 (3.0 %) on the all target and 5/3,238 on the organic target receive this list. The numeric effect is small, because the MostPop and MostPop-org top lists are almost identical (ARP@10 0.360 vs 0.357). The scenario is still not purely organic. | Make the fallback depend on the scenario: `mostpop_list(..., "pop_org" if w == 0 else "pop")`. Also log `fallback_users` into metrics/runs. For Organic, also report the metrics on users that have factors (§13 row "Large organic-only data loss"). |
| B3 | `src/fbloop/audit.py:87` (`spearman_org_rec` over the union catalog) | **Medium** (misleading headline number) | Every union item has organic > 0 or rec > 0. So about 60 % of items sit on an axis (train-window replica: 35 % organic-only, 25 % rec-only). That structurally deflates the rank correlation. Train-window replica: union **0.29**, both > 0 **0.63**, n_all ≥ 10 **0.38**, top-10k by all **0.25**. | Keep the union value, but also report Spearman on items with n_all ≥ 10 and on the top-10k. Use those values in the text. |
| B4 | `scripts/06_train_scenarios.py:69-71`, `perf.step` | Low | The crosscheck overlap (T6 acceptance ≥ 0.99) and the factor/rec CHECK lines only go to stdout, and the scenario stdout is not saved (only `logs/tune.out` exists). The T6 acceptance cannot be checked from the artifacts. | Persist `ov`, `bad`, `dec` and `n_fb`, for example by having `perf.step` also write `info.get("extra")` into runs.jsonl. Run scenarios with `| tee logs/scenarios_<phase>.out`. |
| B5 | `src/fbloop/evalrun.py:26-31` (`_drop_old`) + `results.write_metrics` | Low (data loss if misused) | `metrics.csv` is read, modified and written without a lock. If `05_tune_als.py` and `06_train_scenarios.py` (or `07`) run at the same time, rows are lost silently. The rewrite also turns int columns with NaNs into floats (cosmetic). | Run the scripts strictly one after another, which also suits 16 GB RAM. A sturdier option: write one CSV per run (`results/metrics/{phase}_{run_id}.csv`) and concatenate them in `08_report`. |

No leakage bugs found. Split, metric and scoring logic is correct (see b).

## (b) Verified correct

- **Splits/gap.** val: train `< 25,823,600`, target `[25,825,400, 25,911,800)`. test: train `< 25,911,800`, target `[25,913,600, 26,000,001)`. The gap events are unused. This matches [CODE] `flat_split_train_val_test`. The checks in `ingest_report.json` pass: max train ts, target window, contiguous u/i, event-sum identity, head mass ∈ [0.2, 0.2004].
- **Train-only statistics.** `pop`, `phi`, `is_head`, MostPop and MostPop-org lists, user profiles (`arp_profile*`), `in_train`, and the id maps all come from that phase's `train_pairs` only. The dislike net state uses feedback with `ts < train_end` only. Targets are not dislike-filtered (as in [CODE]). RQ1 uses all-time data, which is fine because it is descriptive and not used for selection.
- **Targets.** Unique (uid, item) rows: I found 0 duplicates. Users are restricted to train users. `is_org = n_ev_org > 0` is boolean, and the organic filter `cast("boolean")` works. Out-of-catalog targets (1.4 %) stay in |T|.
- **Metrics vs §6.** The IDCG table indexing is correct (`element_at(a, min(|T|,k)+1)`). Recall uses min(|T|,k). Users without recs score 0. Out-of-catalog recs would get phi 0 and count as tail. Gini's closed form over zero-filled n is correct, and it matches a brute-force numpy Gini. Coverage, ARP, APLT and group-level PopLift are correct. The official variant uses Σn_ev in IDCG and recall with binary hits, and official ≤ clean as expected. MostPop Coverage@100 = 100/|I| and Gini@100 = 1 − 100/|I| exactly. Random Coverage@100 0.519 = 1 − e^(−459,900/628,357). Random APLT ≈ 1 − 1,900/628,357.
- **ALS input.** `r = log1p(n_org + w·n_rec)` with a `r > 0` filter. w = 0 keeps exactly the n_org > 0 pairs. `full_bin` sets r = 1 after the filter. Spark implicit ALS gives c = 1 + α·r and p = 1[r > 0], as specified.
- **Scoring.** `argpartition(-S, kk-1)[:, :kk]`, then a stable sort on −score, is a correct top-k. The `i` and `u` positions map back through `ids_` and the broadcast id maps. There are 0 duplicate recs and 0 out-of-catalog recs. All 9,208 users are scored (Full fallback = 0), with 500 rows per user. One small point: ties are broken by argpartition order. That is irrelevant for float scores.
- **RQ1 audit.** The Gini over the union catalog includes zeros. The top-1 % share is ranked by each row's own counts. The head is the smallest prefix with ≥ 20 % of all-event mass (`searchsorted + 1`). Spearman is Pearson on average ranks. Rec share of listens is 48.3 % (paper 5B 48.7 %) and of likes 43.0 % (42.3 %).
- **Re-ranking code.** Min-max `s_norm` per user, log-pop `p_norm`, ties broken by original rank. λ = 0 reproduces the original order exactly, because the transform is monotone and ties go to rank.

## (c) What the numbers say (for the proposal/report)

1. **The pipeline reproduces benchmark scale.** Untuned ALS has official-variant NDCG@10 **0.0340**, against the paper's 0.0407 (0.84×). MostPop is 0.0166, against 0.0186 for the paper's decayed MostPop. Random is about 0. On val, tuning already reaches 0.0381 (α = 1). So the setup is a credible replica of the Yambda-50M Listen+ benchmark.
2. **Accuracy here mostly measures repeat prediction.**
   - 66 % of test target pairs are repeats, and 78 % of organic ones.
   - **94 %** of ALS hits@10 are items the user already played in train, and 75 % of ALS top-10 slots are already in the user's profile.
   - On novel targets, ALS NDCG@10 is **0.0032**, about 10× below the all-target value.
   - A trivial "replay most recent items" list scores NDCG@10 **0.143** (all) and **0.199** (organic) on a 1,000-user sample. ALS on the same sample scores 0.031 and 0.021.
   - Conclusion: feedback-loop effects on *discovery* must be read on novel items. All-target accuracy mainly rewards re-surfacing history.
3. **The "organic is harder" gap is a target-set artifact, not a loop effect.**
   - ALS NDCG@10 is 0.0344 on the all target and 0.0286 on the organic target. But mean |T_all| = 27.8 and mean |T_org| = 15.8, and the user populations differ.
   - Paired comparison on the 1,484 users who have both target kinds: ALS fits organic and rec-driven targets **equally** (0.0234 vs 0.0232). MostPop fits organic targets **1.9×** better (0.0171 vs 0.0091).
4. **RQ1: rec-driven consumption is narrower but not more mainstream (event-weighted). Treat "pushes the tail" as a hypothesis for now.**
   - Rec Listen+ reaches 410k items against 476k for organic, despite 8 % more events. That gives a higher union-catalog Gini (0.911 vs 0.897).
   - The higher Gini comes from *breadth*. The top-1 % share is equal (0.452 vs 0.455).
   - Head share (0.188 vs 0.213) and event-weighted item popularity (1,617 vs 2,007) are lower for rec.
   - The two sides favour different items: top-1000 Jaccard 0.35, Spearman 0.38 on items with ≥ 10 events and 0.25 within the top-10k.
   - **Caveat.** At user level on the test day, rec and organic targets have the same popularity relative to the user's profile (lift −0.015 vs −0.016, head share 0.225 vs 0.226). Heavier users are also more rec-driven (ρ = −0.19 between organic share and activity). So the pooled difference may partly be user composition.
5. **ALS amplifies popularity relative to user history and to actual consumption.**
   - ARP@10 is 0.104 against a profile ARP of 0.043, so **PopLift@10 = 1.41** (MostPop 7.36).
   - The 1,900 head items (0.3 % of the catalog, 20 % of training pairs) take **56.5 %** of top-10 slots. Coverage@100 is 4.3 %.
   - The items users actually consumed on the test day have a lift of about −0.02, whether organic or rec-driven. So ALS's lists are more popular than what any group of users consumes, and more so than the deployed recommender's consumption.
   - Gini@10 is saturated (0.994 vs Random 0.932). Do not use it as evidence.
6. **Accuracy-optimal tuning increases popularity bias.** On val at reg 0.01, α = 1 against α = 10 gives NDCG@10 0.0370 vs 0.0344, PopLift@10 **2.54 vs 1.44**, and Coverage@100 0.020 vs 0.040. Choosing hyperparameters by NDCG@10 will pick the more popularity-biased model. This swing of about 1.1 in PopLift is likely larger than the scenario effects. That is itself a reportable trade-off, and it is why change d1 runs every scenario at two settings.

## (d) Recommended changes for the remaining work (3)

1. **Add a volume-matched control and an HP-robustness pair to RQ2.**
   - New scenario `full_sub`: for each user, a random subsample (seed 42) of Full pairs of size `n_profile_org`, with w = 1. That is about 6 lines (`row_number() over (partition by uid order by rand(42)) <= n_profile_org`).
   - Organic − full_sub isolates contamination at equal data volume per user. Without it, Organic conflates "no rec signal" with "60 % less data".
   - Give full_sub the same fallback as Organic (`pop_org`, see B2), so the fallback populations are identical.
   - Run {full, dw_0.5, organic, full_sub} at the val-best setting **and** at the best α = 10 setting. One run is about 2 min (fit 70 s, scoring 25 s, metrics 10 s), so this adds about 15 min.
   - Keep the same HPs across scenarios. Spark's ALS-WR scales λ per rating count, and the matched control removes the volume confound under identical HPs.
2. **Make novel-only evaluation a core metric (promote T12) for the ALS scenarios, MostPop and the re-rank.**
   - In `topk_from_factors`, join a per-user `collect_list(i)` of train pairs to the user factors (about 36 MB int32 in total) and set `S[row, seen] = -inf` before argpartition. Add `variant="novel"`, which filters targets to `~in_train`.
   - The K = 500 list cannot be post-filtered: mean profile size is about 970 pairs and 65 % of the top-100 is already seen.
   - MostPop-novel: anti-join the global top-5,000 with each user's train pairs and keep the first 100.
   - Re-rank the masked top-500 as well.
   - Report every RQ2/RQ3 table on both "all" and "novel".
3. **Replace pooled organic-vs-all comparisons with paired comparisons.**
   - (a) Add `target="rec"` (`~is_org`) to `metrics.evaluate`, `evalrun` combos and the per-user output. Compare organic vs rec on users who have both (n ≈ 1,484) with the paired bootstrap planned in T10.
   - (b) Add a user-level RQ1 table: per user, the head share and mean phi of organic vs rec Listen+, with the paired median difference and its CI. This decides whether finding (c4) is behavioural or compositional.

Keep tuning as is: NDCG@10 on val/all, pre-registered and already running. Report the full tuning table with PopLift and Coverage as the accuracy–bias frontier. **The re-ranking design is sound.** On a 500-user sample, the median `s_norm` is 0.81 at rank 10, 0.45 at rank 100 and 0 at rank 500. `p_norm` spans 0.52–0.93 in the top-500, with a per-user SD of 0.085. So λ = 0.25 is mild and λ = 1 is aggressive, a sensible grid. Interpret it mainly through the novel variant, because on all-targets the re-ranker mostly demotes the user's own popular repeats.

## (e) Open risks

- **The Recency baseline beats ALS by about 4.5× on all-targets.** Reviewers will ask about it. At minimum, cite the sample numbers as context. A 10-line `recency` baseline (top-100 train pairs by `last_ts`) is cheap if time allows.
- **"Rec-driven" means any algorithmic surface, and there are no impression logs.** The study observes consumption, not exposure, so RQ1 cannot separate what the recommender showed from what users accepted. State this in the limitations.
- **The evaluation is one day with 4,599 users (50 % of users).** Use the paired bootstrap, and do not claim differences whose CI includes 0. This matters especially for the organic target (3,238 users) and the paired subset (1,484).
- **Metric definitions.** Gini is saturated. APLT's head (20 % pair mass = 1,900 items) makes "tail" 99.7 % of the catalog, so present APLT as "head share of slots = 1 − APLT". Organic cannot recommend 154,457 catalog items (24.6 %) that have no organic pair, so its Coverage drop is partly mechanical. Report Coverage against the recommendable set as well.
- **PopLift on all-targets partly reflects which history items ALS re-surfaces,** since 75 % of its top-10 slots are seen items. The novel variant (d2) removes this.
- **Operations.** Do not run Spark jobs concurrently (RAM, and B5). Rank-128 tuning roughly doubles worker memory during scoring (V ≈ 320 MB per worker). Re-run `02_build_splits.py --force` after any `01 --force`.
