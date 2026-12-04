# REVIEW 2: verification of v2 and a check of the scientific story (2026-12-04)

Scope: the CHANGES_v2 implementation (novel mode, `rec` target, `full_sub`, fallbacks, B1–B5 fixes, `08_report.py`), every table in `results/tables/`, `results/SUMMARY.md`, and the figures.
Method: I read the code. I recomputed headline numbers in pandas from the saved recs, processed tables and per-user files, without Spark. I also ran three small extra analyses: the RQ1 decomposition, the RQ2 per-user mechanism, and PopLift relative to each model's actual input. The scratch scripts are in `/private/tmp/claude-501/s/421956026248/scratchpad/`. I did not edit any source or result file.

---

## (a) Verification results

### Recomputed from saved recs (independent pandas code) — all match to 4 decimals

| Quantity | Recomputed | Table |
|---|---|---|
| H1 Full novel/all NDCG@10 / PopLift@10 (n) | 0.01356 / 1.6635 (3,563) | 0.0136 / 1.6635 |
| H1 Full repeat/all NDCG@10 / PopLift@10 (n) | 0.03886 / 2.0779 (4,599) | 0.0389 / 2.0779 |
| H1 Organic novel/all NDCG / PopLift | 0.01247 / 2.1514 | same |
| H1 full_sub novel/all NDCG / PopLift | 0.01268 / 2.0539 | same |
| Organic − Full ΔPopLift (novel/all H1) | +0.4878 | +0.4878 |
| full_sub − Full ΔPopLift | +0.3904 | +0.3904 |
| Organic − full_sub ΔPopLift, 95 % CI | +0.0975 [0.050, 0.143] | +0.0975 [0.0501, 0.1443] |
| rerank λ=1 − Full ΔPopLift | −0.5717 | −0.5717 |
| Organic vs Full on novel/organic NDCG | 0.01845 vs 0.01325 (n 1,891) | 0.0185 vs 0.0133 |

### Implementation checks (all pass)

- **Novel masking.** I checked all 17 `__novel` rec sets against the test `train_pairs`. There are **0** seen items, every one of the 9,208 users has recs, every list has exactly 100 (or 500 for Full) unique items, and there are no duplicates. Novel targets are filtered with `~in_train` (`metrics.py:50`). Users are evaluated when they have ≥ 1 novel target of that type: n = 3,563 all, 1,891 organic, 2,546 rec. The mask uses the Full profile for every scenario, as specified (`recommend.py:26-58`).
- **`rec` target.** `n_ev > n_ev_org` (`metrics.py:55-57`). The per-user parquet has all three targets.
- **`full_sub`.** 3,523,222 rows, which equals Σ `n_profile_org`. The per-user count equals k_u for **all** users (0 mismatches). It is a strict subset of `train_pairs` with no duplicates. The same users get no factors as in `organic` (8,792 user factors in both). The sample is materialised once, so H1 and H2 share it.
- **Fallbacks.** The 416 users with k_u = 0 get **identical** lists in `organic` and `full_sub`, in both modes. Those lists equal MostPop-org (`pop_org`) in repeat mode and masked MostPop-org in novel mode. So the fallback is neutral in the Organic − full_sub contrast.
- **Bootstrap (`08_report.py:120-155`).** Users are resampled with paired indices. Group PopLift = mean ARP / mean profile ARP − 1 is recomputed on every resample with the same profile for both arms. This is correct. Two caveats:
  - The index matrices are shared across comparisons with equal n. That is harmless, but the CIs are not independent.
  - The CIs cover user sampling only, not ALS seed or `full_sub` sample variance (see c).
- **`poplift_input` after B1.** The numerator and denominator are averaged over users with a non-null profile (`metrics.py:99-118`). The Organic value is now identical for `organic` and `organic_factored_only` (1.9018). This is correct, but see B7.
- **Rating scale.** Mean r = log1p(·) is **1.185** for organic input, 1.168 for `full_sub` and 1.141 for Full, with a median of 0.693 for all three. The α × rating-scale confound between Organic and full_sub is therefore negligible.
- **Input popularity.** Mean φ of the input pairs is 0.0379 for organic and 0.0374 for full_sub. Head-pair share is 0.200 vs 0.201.
- **Catalogs.** Organic has item factors for 473,900 items (75.4 %). `full_sub` has factors for only **426,521 (67.9 %)**. So `full_sub` is *more* catalog-restricted than Organic. Among novel rec targets, the share whose item is unrecommendable is 8.5 % for Organic and 6.0 % for full_sub. The catalog restriction therefore does not explain Organic's weakness on rec targets.
- Other passing checks:
  - Crosscheck overlap with `recommendForUserSubset` is 0.9998–1.0 for every freshly fitted model.
  - λ = 0 reproduces Full@100 exactly.
  - ARP is monotone in λ.
  - 186 checks pass. The 8 FAILs are the intended fallback flag.

### Bugs / reporting defects

| # | Where | Severity | Problem | Fix |
|---|---|---|---|---|
| B6 | `08_report.py:299-310` → SUMMARY RQ2 lines | **Medium-High** (changes the decomposition) | The headline Organic/full_sub vs Full deltas include the 128 novel (136 repeat) evaluated fallback users. These users get MostPop-org lists with PopLift ≈ 6.5. On the same factored users (novel/all H1): Organic − Full is **+0.30 [0.25, 0.36]**, not +0.49, and full_sub − Full is **+0.20 [0.18, 0.23]**, not +0.39. Organic − full_sub is unchanged (+0.10), because the fallback cancels there. So "mostly volume (0.39 of 0.49)" becomes **volume ≈ 2/3 and residual ≈ 1/3 of the ALS effect, plus a separate cold-start component of ≈ +0.19.** | Make the `*_factored_only` rows the headline. Report Organic − Full as three parts: cold-start fallback (+0.19), volume (+0.20) and residual (+0.10). |
| B7 | `06_train_scenarios.py:20` (`full_sub` uses `profile_col="arp_profile"`) | Medium if PL_input is used | `poplift_input@10` covers different populations. Organic's excludes the fallback users, because `arp_profile_org` is null for them. full_sub's includes them. As a result, main tables show organic 1.90 vs full_sub **2.05** (novel/all H1), but on the same users the values are **1.90 vs 1.89**. full_sub also uses the full profile instead of its actual sample: 0.0423 vs 0.0424 on the same users, which is negligible. | Compute PL_input in the report from the per-user files on factored users. Use the actual input-profile ARP: `arp_profile_org` for Organic, the sample mean φ for full_sub. Numbers are in (b) RQ2. |
| B8 | `08_report.py:292-296` (hard-coded "mainly compositional" sentence) | **Medium** (RQ1 claim) | The SUMMARY's sign-reversal argument mixes two popularity definitions. The pooled 0.213 vs 0.188 comes from the all-time **event-count** head (1,259 items, `audit.py:43-46`). The user-level table uses the train-window **pair-count** head (`items.is_head`, `08_report.py:165`). Under the pair-count head, the pooled event-weighted shares are 0.240 (organic) vs **0.242 (rec)**: the pooled gap is +0.002, so there is no reversal for that definition. The conclusion text is also hard-coded, not data-driven. | Report one definition consistently, and add the decomposition in (b) RQ1. |
| B9 | `08_report.py:198` (stage regex `\w*$`) | Low (figure) | `\w` does not match ".", so run_ids with `reg0.1`, `w0.5` or `lam0.25` are not collapsed. `perf_stages.png` ends up with about 90 bars instead of about 10 stages. | Use `[\w.]*$` and map `tune_fit*` to `fit` (or keep it separate). |
| B10 | `plots.py` (figures) | Low | `pareto_*`: the x-axis runs to 7 because of MostPop, so the ALS points sit within 1 unit of each other and their labels overlap. `paired_org_vs_rec.png` (novel panel): the tick labels overlap. Repeat panel: recency (0.14) squashes everything else. `rq1_lorenz.png` is saturated (union catalog with zeros) and nearly uninformative. | Pareto: put the baselines in an inset or as text, drop the `factored_only` rows, add ΔCI error bars, and plot novel/all next to repeat/all. Paired figure: plot recency separately. Lorenz: use log-x or the top-10 % zoom. |

No leakage, masking, sampling or metric bugs were found. Every scientific number I recomputed is right. The issues above concern which numbers are headlined and how they are interpreted.

---

## (b) Claim-by-claim verdict

### Claim 0 — "Accuracy on this benchmark is mostly replay"
**Well supported.**
- Recency gets 0.147 vs ALS 0.039 (3.8×), and 66 % of target pairs are repeats.
- A new fact worth adding: **75 % of novel (discovery) target pairs are rec-driven** (32,303 of 43,095).
- So novel/all accuracy largely measures "predicting what the production recommender will surface".

*Phrasing:* "Under the official protocol, a non-learned 'replay the last 100 tracks' list outperforms tuned ALS by 3.8× (NDCG@10 0.147 vs 0.039), because two thirds of next-day listens are repeats. We therefore report discovery accuracy separately (unseen items only). There, ALS reaches NDCG@10 0.0136 against 0.0062 for MostPop."

### Claim 1 — RQ1: "pooled gap is compositional (Simpson-like)"
**The direction is right, but the evidence as presented is mixed-definition and the reversal is overclaimed.**
I ran the decisive cheap analysis: a reweighting decomposition. Pooled gap (rec − org) = composition term + within-user term. The within-user term evaluates rec behaviour at organic user weights.

| Popularity definition | Pooled org / rec | Gap | Composition | Within-user (event-wtd) | Per-user median (org − rec), users ≥ 5/5 |
|---|---|---|---|---|---|
| All-time, event-count head (the audit's) | 0.213 / 0.188 | −0.024 | **−0.020** | −0.003 | −0.001 (≈ 0) |
| All-time, event-weighted mean item pop | 2007 / 1617 | −390 | −169 | −210 | — |
| Train window, pair-count head, event-wtd | 0.240 / 0.242 | +0.002 | **−0.017** | +0.020 | −0.019 [−0.022, −0.016] |
| Train window, mean φ, event-wtd | 0.0459 / 0.0436 | −0.0023 | −0.0030 | +0.0009 | −0.0016 |
| Train window, pair-count head, pair-wtd | 0.200 / 0.212 | +0.012 | −0.021 | +0.033 | −0.022 |

What is robust: the **composition term is negative under every definition**, at about −0.02 head share. Rec-driven events come disproportionately from users with niche taste. This fits ρ = −0.19 between organic share and activity. Under the audit's own definition, about **85 % of the pooled head-share gap is compositional**.

The *within-user* sign depends on the definition:
- With pair-count popularity (the one ALS and PopLift use), rec listens are more mainstream than the same user's organic listens.
- With event-count popularity, they are about equal.
- For event-weighted mean popularity, the within term is even negative.

*Phrasing:* "Pooled over all events, rec-driven Listen+ looks less head-heavy than organic (0.188 vs 0.213). A within/between-user decomposition attributes about 85 % of this gap to *who* consumes via recommendations: heavier users with nichier taste. It is not driven by recommendations steering a given user to the tail. Within users, rec-driven listens are as popular as organic ones or slightly more popular (median paired head-share difference 0.019 under the pair-popularity definition used by our models)." Drop "Simpson-like" unless you show it on a single definition. With the pair-count head the pooled gap is about 0, not reversed.

### Claim 2 — RQ2: removing rec-driven data increases PopLift; volume dominates; small residual
**The direction is well supported. The magnitudes are overstated (B6), and the "contamination residual" is mostly input composition, not amplification.**

**Decomposition** (novel/all H1, factored users, n = 3,435):

| Contrast | ΔPopLift@10 | 95 % CI |
|---|---|---|
| Organic − Full (total ALS effect) | +0.30 | [0.25, 0.36] |
| full_sub − Full (volume) | +0.20 | [0.18, 0.23] |
| Organic − full_sub (residual at equal volume) | +0.10 | [0.05, 0.16] |
| Cold-start fallback (separate) | ≈ +0.19 | on the 3.6 % of users with no organic history |

H2 gives the same picture: +0.37 total, +0.17 volume, +0.20 residual.

**The residual is explained by what is left in the input, not by ALS amplification.**
- On the same users, the Organic input profile is 3 % more popular than the volume-matched sample: ARP 0.0437 vs 0.0424.
- Amplification relative to each model's *own* input is equal at H1: PL_input **1.90 vs 1.89** (novel), 2.37 vs 2.38 (repeat). At H2 Organic is +0.11 higher (1.81 vs 1.70), so about half the H2 residual remains.
- The residual is heterogeneous across users and changes sign. By quartile of user organic share (novel, H1):

  | Quartile | ΔPopLift | Δinput φ |
  |---|---|---|
  | Q1 (rec-heavy) | +0.42 | +0.006 |
  | Q2 | +0.20 | |
  | Q3 | −0.03 | |
  | Q4 (organic-heavy) | −0.18 | |

  Spearman(ΔARP, Δinput φ) = 0.49. For rec-heavy users, the few organic listens are mainstream (searched-for hits). Training only on them yields more popular lists.
- The organic-target users show no residual: ΔPopLift −0.04 [−0.10, 0.02].

**Accuracy: "within CI on novel/all" hides the strongest RQ2 result, which is *target alignment*.**
At equal volume, Organic − full_sub gives:

| Target | ΔNDCG@10 | 95 % CI |
|---|---|---|
| novel/organic | **+0.0048** | [0.0017, 0.0081] (+36 %) |
| novel/rec | **−0.0037** | [−0.0053, −0.0021] (−39 %) |
| repeat/organic | +0.0103 | [0.0069, 0.0137] |

The two effects cancel on "all". H2 shows the same pattern (organic-novel +0.0025, CI just includes 0). The catalog restriction does not explain the rec drop: unrecommendable target shares are 8.5 % vs 6.0 %. Models trained on rec-driven logs are rewarded offline for predicting rec-driven consumption, which is the production policy's footprint. This is a feedback-loop effect on *evaluation*. I think it is the most interesting result of the project.

**Supporting evidence without volume change.** `dw_0.5` (same pairs, rec down-weighted) also raises PopLift: +0.08 [0.07, 0.09] at H1 and +0.22 at H2. The caveat is that it also lowers the confidence on rec pairs.

*Phrasing:* "Removing recommendation-driven interactions does not reduce ALS popularity bias; it increases it.
- Organic-only ALS lists have +0.30 [0.25, 0.36] higher PopLift@10 than Full on the same users. Users with no organic history fall back to a popularity list, which adds more on top.
- About two thirds of the increase is the loss of data volume: a random sample of the same per-user size gives +0.20.
- The remainder (+0.10) matches the higher popularity of the organic input itself. Relative to its own input, the organic model amplifies popularity exactly as much as a volume-matched mixed model (PopLift_input 1.90 vs 1.89).
- At equal volume, training data provenance mainly changes *what is predicted*. Organic-only training improves discovery accuracy on organically found items by about 36 % and lowers it on recommendation-driven items by about 39 %. The two effects cancel on the standard all-target metric."

### Claim 3 — RQ3: re-ranking λ = 1
**Well supported across both HP sets, all targets and both modes.**
- ΔPopLift −0.57 [−0.59, −0.55] (novel/all H1).
- ΔNDCG +0.0004 [−0.0006, +0.0014]. The CI rules out losses above about 4 %.
- Repeat ΔNDCG −0.0007 [−0.0017, +0.0003].

"34 %" is a ratio of lifts. Report raw quantities as well:
- ARP@10 0.113 → 0.089 (−21 %)
- head share of top-10 0.61 → 0.49
- Coverage@100 0.047 → 0.061 (+30 %)

Caveats:
- The candidates are Full's top-500.
- The λ grid never reaches the accuracy knee.
- PopLift stays > 0 (1.09).

*Phrasing:* "A popularity-penalised re-rank of the top-500 (λ = 1) cuts the popularity of the top-10 by 21 % (PopLift 1.66 → 1.09; head share 0.61 → 0.49) and raises catalog coverage by 30 %, with no detectable loss in discovery accuracy (ΔNDCG@10 +0.0004, 95 % CI [−0.0006, +0.0014]). It is the only intervention we tested that lowers popularity bias. Data-side interventions raise it."

### Claim 4 — "Hyperparameters move PopLift more than scenarios do"
**Overclaimed as stated.**
- α = 1 → 2.06 is the rank-128 fit. α = 40 → 0.56 is a rank-64 fit that costs 30 % NDCG (0.0401 → 0.0281).
- The figures are on val, repeat/all only, while the scenario deltas are test novel.
- On test, H1 vs H2 differ by only 0.15 PopLift (novel/all), which is smaller than the +0.30 Organic − Full effect.

What *is* supported:
- At rank 64, reg 0.1, α ∈ {1, 10, 40} gives PopLift {2.36, 1.41, 0.56} at NDCG {0.0381, 0.0358, 0.0281}.
- Within the near-optimal band (val NDCG ≥ 0.0358, within about 11 % of the best), PopLift spans **1.41–2.36**.
- NDCG-based selection picks from the biased end.

*Phrasing:* "Tuning by NDCG@10 selects low-confidence (α = 1) models that are markedly more popularity-biased. Among settings within about 10 % of the best validation NDCG, PopLift@10 ranges from 1.4 to 2.4, a spread larger than the effect of removing recommendation-driven data. The re-rank achieves a comparable reduction (−0.57) at no measurable accuracy cost." To make the claim on test/novel, see item 3 in (c).

### Confounds summary

| Confound | Verdict |
|---|---|
| full_sub vs Organic catalog | Not a driver. full_sub is more restricted (67.9 % vs 75.4 %), and unrecommendable target shares are similar. It does contribute to the Full − full_sub "volume" effect. Call that effect "less data (fewer pairs *and* fewer items)". |
| Fallback users | A major driver of the deltas vs Full (B6). Neutral for Organic vs full_sub. |
| α × rating scale | Negligible for Organic vs full_sub (mean r 1.185 vs 1.168). Relevant for dw_0.5. |
| One test day, one seed | The CIs cover user sampling only. The +0.10 residual and the H2 organic-novel accuracy gain are the results at risk from seed and sample variance. Run item 2 in (c). |
| No exposure logs | "Rec-driven" means consumption from any algorithmic surface. RQ1 is about consumption, not exposure. |

---

## (c) Remaining work (prioritised, ≤ 5)

1. **Fix reporting and rewrite SUMMARY claims (B6–B9)** — about 3 h, pandas only. Add these to `08_report.py`:
   - (i) RQ2 headline on factored users, split into three components (cold-start, volume, residual)
   - (ii) PL_input on the same users against the actual input profile
   - (iii) the organic-share quartile table for Organic − full_sub
   - (iv) the RQ1 decomposition table (one popularity definition as primary, the other as robustness)
   - (v) a "target alignment" table (Organic − full_sub ΔNDCG by target)

   Replace the hard-coded RQ1 sentence with numbers.
2. **Seed robustness (worth it).** Run ALS seeds 43 and 44 for full, organic and full_sub at H1, plus one extra `full_sub` sample (seed 43). That is about 7 fits at about 2.2–3.7 min each, plus scoring and metrics in both modes (about 1.5 min). Total compute is about **1 h**, unattended. Report the seed SD of ΔPopLift and ΔNDCG next to the bootstrap CIs. This decides whether the +0.10 residual and the organic-target gain are reportable.
3. **Put HP and re-rank on one test frontier.** About 30 min of compute.
   - Fit Full at α = 40 (rank 64, reg 0.1) and α = 10 (rank 128) on test, both modes.
   - Extend the re-rank grid with λ ∈ {2, 4} to find where NDCG starts to drop.
   - Time `recommendForUserSubset` on all 9,208 users once, for a fair Big Data comparison.

   This turns Claim 4 into a test-set statement.
4. **Figures** — about 3 h.
   - Pareto, novel/all and repeat/all, zoomed on the ALS points, with baselines as an inset and ΔCI bars.
   - Stacked bar of the RQ2 components (cold-start / volume / residual).
   - Target-alignment dot plot (Organic − full_sub by target, both HP sets).
   - RQ1 decomposition bar.
   - Fixed `perf_stages` and a log-x Lorenz plot.
5. **Write-up** — 2–3 days. It needs a methods section (novel/rec targets, the `full_sub` control, the PopLift definitions), the results above, and a limitations section (exposure unobserved, one day, popularity definitions, fallback policy). The Big Data section is (d).

**500M scale-up: not worth it.**
- The scientific questions do not need it.
- 500M has about 10× the users, so fits and scoring would grow about 10×. Rank-128 ALS already shuffles 9.7 GB per fit on 9M pairs, which is risky on a 16 GB laptop this close to the deadline.
- If the report needs scaling evidence, use a cheap strong-scaling run (`local[1|2|4]`) or a 25/50/100 % user-subsample curve for ALS fit and top-K. That takes about 1 h and is optional, after items 1–4.

---

## (d) Big Data facts (from `perf.csv`, `runs.jsonl`, `ingest_report.json`)

- **Data reduction.**
  - Input: 47.79 M events (367 MB parquet; 10 k users, 934 k items, 301 days).
  - After ingest: 29.44 M Listen+ and 1.32 M feedback rows (171 MB zstd), written in about 20 s.
  - Per phase: 8.96 M (user, item) training pairs (91 MB), 628,357 items, 9,208 users, 127,833 test target pairs.
- **ALS cost is dominated by shuffle, not input size** (`local[4]`, 6 GB driver, 8×8 blocks, 10 iterations).

  | Fit | Wall time | Shuffle written |
  |---|---|---|
  | Rank 64, 8.96 M pairs | 70–90 s | 4.9 GB |
  | Rank 128, 8.96 M pairs | 223–229 s | 9.7 GB (about 100× the input bytes) |
  | 3.5 M-pair Organic / full_sub (rank 128) | 134–136 s | 6.0–6.4 GB |

  There was 0 B of memory or disk spill across all 165 logged steps.
- **Distributed exact top-K.**
  - Broadcast item factors with a `mapInPandas` NumPy argpartition score 9,208 users × 628 k items at rank 128 (about 1.5 TFLOP), producing exact top-500 lists (4.6 M rows) in **23–34 s**, with 0.26–0.5 GB shuffle. That is about 3.5 ms per user.
  - The novel-mode seen-item mask (a `collect_list` join) adds about 0.15 GB of shuffle and almost no time.
  - Spark's `recommendForUserSubset` took 3–10 s for just 200 users (15–50 ms per user) and agreed with our lists at 0.9998–1.0 top-100 overlap.
  - The timing is indicative only: run the full-population timing (item 3 in c) before quoting a speed-up.
- **End to end.** The whole logged pipeline takes about **58 min** of step wall time and writes 122 GB of shuffle in total. It covers 8 tuning fits, 2 HP sets × 4 scenarios × 2 eval modes, re-ranking and about 60 metric evaluations. A full metric evaluation (3 targets, Spark SQL) takes 6–12 s.

---

## (e) Key findings for the proposal (preliminary results)

- Our PySpark replica of the Yambda-50M Listen+ benchmark reproduces the published scale: ALS NDCG@10 0.0385 vs the reported 0.0407, and MostPop 0.0166 vs 0.0186.
- Standard offline accuracy mostly measures replay. Two thirds of next-day listens are repeats, and a non-learned "replay recent tracks" list beats tuned ALS by 3.8×. We therefore also evaluate discovery (unseen items). There, 75 % of what users discover arrives through recommendation surfaces.
- Recommendation-driven listening looks less mainstream when pooled, but about 85 % of that gap reflects *which* users rely on recommendations (heavy users with niche taste). Within a user, rec-driven listens are as popular as organic ones or slightly more popular.
- ALS amplifies popularity strongly: its top-10 lists are 2.7× as popular as users' own histories on discovery (PopLift@10 = 1.66).
- Removing recommendation-driven training data does *not* reduce this bias; it raises it (PopLift +0.30 on the same users).
  - About two thirds of the increase comes from losing data volume.
  - The rest matches the higher popularity of what remains in the organic input.
  - Relative to its own input, an organic-only model amplifies popularity as much as a volume-matched mixed model does.
- Training data provenance changes *what* a model predicts well. Organic-only training improves discovery of organically found items by about 36 % and worsens it on recommendation-driven items by about 39 %. The two effects cancel on the standard metric, so offline evaluation on logged data rewards imitating the production recommender.
- A simple popularity-penalised re-rank cuts the popularity of top-10 lists by 21 % (head share 0.61 → 0.49) and raises coverage by 30 %, with no detectable accuracy loss. It is the only intervention we tested that reduces the bias.
- Accuracy-driven tuning selects the more biased models. Among near-optimal settings, popularity lift varies from 1.4 to 2.4, a larger spread than the effect of removing recommendation-driven data.
