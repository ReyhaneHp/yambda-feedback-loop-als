# ARCHITECTURE — Feedback-Loop Contamination & Popularity Bias in PySpark ALS (Yambda-50M)

Status: design v1 (2026-12-04). Audience: the coding agent that implements it, and the two team members.
Every choice below is final unless a "verify on real data" check fails (§12). Where a choice departs from
the proposal, it is marked **[deviation]**.

## 0. Sources consulted

- [HF] Yambda dataset card: https://huggingface.co/datasets/yandex/yambda
- [P] Ploshkin et al., *Yambda-5B*, arXiv:2505.22238 (protocol: GTS 300 d / 30 min gap / 1 d test; Listen+ = ≥50 % played; 50M Listen+ iALS NDCG@10 0.0407).
- [CODE] Official benchmark code in the HF repo, `benchmarks/`:
  `yambda/constants.py` (`LAST_TIMESTAMP = 26_000_000`, `TEST_TIMESTAMP = LAST_TIMESTAMP - 86400`, `GAP_SIZE = 1800`, `TRACK_LISTEN_THRESHOLD = 50`),
  `yambda/processing/timesplit.py` (`flat_split_train_val_test`), `yambda/evaluation/metrics.py`, `yambda/evaluation/ranking.py`,
  `models/bpr_als/main.py`, `models/popularity/main.py`, `models/random_rec/main.py`.
- [HKV] Hu, Koren, Volinsky, *Collaborative Filtering for Implicit Feedback Datasets*, ICDM 2008 (confidence, log scaling).
- [A17] Abdollahpouri, Burke, Mobasher, *Controlling Popularity Bias in Learning-to-Rank Recommendation*, RecSys 2017 (APLT).
- [A19] Abdollahpouri et al., *The Unfairness of Popularity Bias in Recommendation*, RMSE@RecSys 2019 (GAP / popularity lift).

What [CODE] tells us. The paper leaves these points out, and they drive several decisions:
1. **Timestamps are seconds** (multiples of 5). `LAST_TIMESTAMP = 26,000,000 s ≈ 300.9 days`. The test day is the fixed window `[25,913,600, ∞)`.
2. **No seen-item exclusion.** `rank_items` is a plain top-k over all items, so items seen in training remain candidates and remain targets.
3. **Targets are not deduplicated.** `test.group_by("uid").agg("item_id")` keeps repeats, and `Targets.lengths` counts them.
4. **Test items not in train are kept** (`drop_non_train_items=False`). Test users must appear in train.
5. **iALS input is binary.** Unique (uid, item) Listen+ pairs get value 1. The run uses `implicit` ALS with `factors=64` and tunes regularization and iterations with Optuna on NDCG@100.
6. **Recall@k = hits / min(|T|, k).** NDCG is macro-averaged, and the ideal DCG uses min(|T|, k). Code comments say the *published* numbers came from earlier, buggy versions: Recall = hits/|T| and NDCG micro-averaged as Σdcg/Σidcg. **Our numbers cannot match 0.0407 exactly.** §6.4 defines an "official-code" variant for the sanity check.
7. **MostPop is not simple counts.** It is time-decayed popularity with a tuned half-life. Coverage denominator = #items in train.

---

## 1. Directory layout and modules

```
Project/
  env.sh, requirements.txt          # exist (setup agent). Add: pytest
  Makefile                          # one target per script (make ingest, make split, ...)
  docs/ARCHITECTURE.md
  src/fbloop/                       # import as `fbloop`; run scripts with PYTHONPATH=src
    __init__.py
    config.py        # all constants & paths (frozen dataclasses; no YAML)
    spark.py         # get_spark()
    perf.py          # step timer, job groups, event-log summariser
    ingest.py        # raw parquet -> typed, checked event tables
    split.py         # split boundaries
    interactions.py  # train pairs, targets, item/user stats, id indexing
    audit.py         # RQ1 statistics
    als.py           # ALS fit + factor persistence
    recommend.py     # distributed top-K scoring
    baselines.py     # Random, MostPop, MostPop-organic
    rerank.py        # popularity-penalised re-ranking
    metrics.py       # all metrics (Spark SQL)
    results.py       # result-row writer, run ids
    plots.py         # matplotlib figures
  scripts/
    smoke_test.py, download_data.py # exist
    01_ingest.py  02_build_splits.py  03_rq1_audit.py  04_baselines.py
    05_tune_als.py  06_train_scenarios.py  07_rerank.py  08_report.py
  tests/test_metrics.py             # toy-data unit tests (local[1])
  data/raw/yambda/flat/50m/multi_event.parquet
  data/processed/ ...               # see §3.8
  data/models/{phase}/{run_id}/{user_factors,item_factors}/   (parquet)
  data/recs/{phase}/{run_id}/       # uid, item_id, rank, score (parquet)
  data/checkpoints/  data/spark-tmp/
  results/metrics.csv  results/runs.jsonl  results/per_user/{phase}/{run_id}.parquet  results/tables/*.csv
  figures/*.png
  logs/spark-events/
```
Why this layout: scripts are thin CLIs, logic lives in an importable package that the tests can use, and every stage boundary is a parquet file. Any stage can be re-run alone, and data sizes per stage can be reported (Big Data angle).

### Module signatures (inputs → outputs)

```python
# config.py
@dataclass(frozen=True)
class Paths: root: Path; raw: Path; processed: Path; models: Path; recs: Path; results: Path; figures: Path; logs: Path
PATHS: Paths
DAY = 86_400; GAP = 1_800
OFFICIAL_LAST_TS = 26_000_000; TEST_START = 25_913_600        # [CODE]
LISTEN_PLUS_MIN_PCT = 50
KS = (10, 100); K_REC = 100; K_CAND = 500
SEED = 42
HEAD_MASS = 0.20
ALS_FIXED = dict(implicitPrefs=True, nonnegative=False, numUserBlocks=8, numItemBlocks=8,
                 checkpointInterval=5, seed=SEED, coldStartStrategy="drop")
ALS_DEFAULT = dict(rank=64, regParam=0.1, alpha=10.0, maxIter=10)      # used for the Dec-8 run
ALS_GRID: list[dict]           # §7
DW_WEIGHTS = (1.0, 0.5, 0.0)    # Full, DW-0.5, Organic-only
RERANK_LAMBDAS = (0.25, 0.5, 1.0)

# spark.py
def get_spark(app_name: str) -> SparkSession

# perf.py
@contextmanager
def step(name: str, spark: SparkSession, **meta) -> Iterator[dict]   # sets job group, times wall clock,
                                                                     # appends a record to results/runs.jsonl
def dir_size_bytes(path: Path) -> int
def summarize_event_log(app_id: str) -> pd.DataFrame                # per job-group: n_jobs, n_stages, n_tasks,
                                                                     # executor_run_s, input_bytes, shuffle_read/write_bytes, spill_bytes

# ingest.py
def read_raw(spark) -> DataFrame
def check_timestamp_unit(df) -> Literal["seconds"]                   # raises / converts, §3.1
def build_event_tables(df) -> tuple[DataFrame, DataFrame]           # (listen_plus, feedback)
def ingest_report(df) -> dict                                       # counts for §12

# split.py
@dataclass(frozen=True)
class Split: phase: str; train_end: int; target_start: int; target_end: int   # train: ts < train_end; target: [start, end)
def compute_splits(max_ts: int) -> dict[str, Split]                 # {"val": ..., "test": ...}

# interactions.py
def train_pairs(lp: DataFrame, fb: DataFrame, s: Split) -> DataFrame      # uid,item_id,n_org,n_rec,last_ts
def index_ids(pairs: DataFrame) -> tuple[DataFrame, DataFrame]           # users(uid,u), items(item_id,i)
def item_stats(pairs, items_idx) -> DataFrame                            # item_id,i,pop,pop_org,pop_rec,n_ev,n_ev_org,phi,pop_rank,is_head
def user_stats(pairs, users_idx, items) -> DataFrame                     # uid,u,n_profile,n_profile_org,arp_profile,arp_profile_org
def targets(lp: DataFrame, s: Split, users: DataFrame, pairs: DataFrame) -> DataFrame
                                                                         # uid,item_id,n_ev,n_ev_org,is_org,in_train
def als_input(pairs: DataFrame, users, items, w: float, binary: bool=False) -> DataFrame   # u,i,r (r>0 only)

# audit.py   (RQ1, §8)
def concentration_table(lp, fb) -> pd.DataFrame
def lorenz_points(lp, fb, n_points: int = 1000) -> pd.DataFrame
def longtail_points(lp) -> pd.DataFrame
def user_organic_share(lp) -> pd.DataFrame
def target_diagnostics(phase_dir: Path) -> pd.DataFrame

# als.py
def fit_als(spark, ratings: DataFrame, params: dict) -> ALSModel
def save_factors(model: ALSModel, out_dir: Path) -> None               # user_factors(u,features), item_factors(i,features)

# recommend.py
def topk_from_factors(spark, user_f: DataFrame, item_f: DataFrame, k: int,
                      users: DataFrame, items: DataFrame, user_block: int = 128) -> DataFrame   # uid,item_id,rank,score
def crosscheck_with_spark(model: ALSModel, recs: DataFrame, n_users: int = 200) -> float     # mean top-100 overlap

# baselines.py
def random_recs(spark, users, items, k: int, seed: int) -> DataFrame
def mostpop_recs(spark, users, items, k: int, col: str = "pop") -> DataFrame   # col="pop_org" -> MostPop-organic
def fill_missing_users(recs, users, fallback: DataFrame) -> tuple[DataFrame, int]

# rerank.py
def rerank(cands: DataFrame, items: DataFrame, lam: float, k_out: int = 100) -> DataFrame

# metrics.py
def evaluate(recs, targets, items, users, *, target: Literal["all","organic"],
             variant: Literal["clean","official"] = "clean", ks=KS) -> tuple[dict[str, float], DataFrame]
                                                                      # (aggregate metrics, per-user metrics)
# results.py
def run_id(model: str, **params) -> str                               # e.g. "als_r64_reg0.1_a10_it10_w0.5"
def write_metrics(rows: list[dict]) -> None                           # append to results/metrics.csv
```

---

## 2. SparkSession (16 GB RAM, local[4])

```python
SparkSession.builder.master("local[4]").appName(app_name)
  .config("spark.driver.memory", "6g")                    # local mode: driver JVM = executor
  .config("spark.driver.maxResultSize", "2g")
  .config("spark.sql.shuffle.partitions", "16")           # ~1 GB data -> 60–100 MB partitions
  .config("spark.default.parallelism", "8")
  .config("spark.sql.adaptive.enabled", "true")
  .config("spark.serializer", "org.apache.spark.serializer.KryoSerializer")
  .config("spark.sql.execution.arrow.pyspark.enabled", "true")
  .config("spark.sql.execution.arrow.maxRecordsPerBatch", "2048")
  .config("spark.python.worker.reuse", "true")
  .config("spark.local.dir", str(PATHS.root / "data/spark-tmp"))
  .config("spark.eventLog.enabled", "true")
  .config("spark.eventLog.dir", str(PATHS.logs / "spark-events"))   # mkdir first
  .config("spark.sql.parquet.compression.codec", "zstd")
  .config("spark.ui.showConsoleProgress", "false")
# after creation:
spark.sparkContext.setCheckpointDir(str(PATHS.root / "data/checkpoints"))
spark.sparkContext.setLogLevel("WARN")
```
- **6 GB driver.** Not 8 as in the smoke test. The top-K step (§5) runs 4 Python workers next to the JVM, each holding about 0.5–1 GB of NumPy. 6 + 4 + OS (~4) ≈ 14 GB stays inside 16 GB. ALS on about 10 M pairs needs well under 3 GB of heap.
- **local[4], not local[10].** It leaves cores for the Python/NumPy workers and macOS. It is also the course requirement.
- **Thread limits.** `get_spark` must set `os.environ` before the JVM starts: `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `VECLIB_MAXIMUM_THREADS=1`, `MKL_NUM_THREADS=1`. Python workers inherit these, which stops 4 workers × 10 BLAS threads from oversubscribing the CPU.
- **Checkpoint dir.** ALS with `checkpointInterval=5` truncates the RDD lineage, which prevents StackOverflowError on long iterations.
- **Event log.** It gives stage times, shuffle bytes and spill for the report (§10) at no extra code cost.
- Wrap long runs in `caffeinate -i` so the Mac does not sleep.

---

## 3. Preprocessing

### 3.1 Timestamp unit check (in `ingest.check_timestamp_unit`)
Compute `max_ts`, `min_ts`, and `n_not_div5 = count(ts % 5 != 0)`.
- If `max_ts > 20,000,000` and `n_not_div5 == 0`, the unit is **seconds** (expected, per [CODE] `LAST_TIMESTAMP = 26e6`). Use as is.
- If `4,500,000 ≤ max_ts ≤ 5,300,000`, the values are 5-second bins: multiply by 5 and log a warning.
- Otherwise raise.

Also assert `max_ts < 26,000,000` and log `max_ts / 86400` (expect ≈ 300.9).

### 3.2 Split boundaries (all in seconds; `split.compute_splits`)
Use the official constant so our split is identical to [P]/[CODE]. The data provides a check only.

| phase | train | gap | target window |
|---|---|---|---|
| test | `ts < 25,911,800` | 1800 s | `25,913,600 ≤ ts ≤ max_ts` (1 day) |
| val  | `ts < 25,823,600` | 1800 s | `25,825,400 ≤ ts < 25,911,800` (1 day) |

The formulas are `TEST_START = 26,000,000 − 86,400`; `train_end(test) = TEST_START − GAP`; `val_start = TEST_START − GAP − DAY`; `train_end(val) = val_start − GAP`. Events in the gaps are unused.

Fallback: if `max_ts < TEST_START`, set `TEST_START = max_ts + 5 − DAY` and derive the rest the same way. Log it, because comparability with the paper is then lost.

The final test-phase models train on everything before `25,911,800`, which includes the val day. This follows [CODE]: hyperparameters are tuned in the val phase, then models are refit on the test-phase train.

### 3.3 Listen+
`event_type == 'listen' AND played_ratio_pct >= 50`.
- `> 100` counts as Listen+ with no cap, because only the threshold matters.
- `NULL` on a listen means not Listen+. The count is logged, and we expect zero.

This is exactly [CODE]. Listen+ applies to both training signal and targets.

### 3.4 Likes, dislikes, unlike, undislike  **[deviation: likes are not training positives]**
- **Training and targets use Listen+ only.** This matches the paper's Listen+ benchmark, which our sanity check uses, and our test targets are Listen+. Likes are only about 1.9 % of events. Mixing them in would need an arbitrary like-to-listen exchange rate that every scenario would inherit. The proposal said "Listen+ and likes": change that sentence.
- **Likes appear in RQ1** as a second event type (organic vs rec concentration).
- **Dislikes remove pairs** from training. We use the net state at train end: `disliked = max_ts(dislike) > coalesce(max_ts(undislike), -1)` over feedback events with `ts < train_end`. Pairs that are net-disliked are dropped from `train_pairs` in every scenario. Log the number of pairs dropped. Targets are **not** filtered, as in [CODE].
- **unlike/undislike:** undislike is used only through the net-dislike rule. unlike is unused (no likes in training). Raw like counts in RQ1 are event counts, not net state. Log both counts, because they are not published for 50M.

### 3.5 Aggregation to pairs (per phase)
`train_pairs`: Listen+ with `ts < train_end`, grouped by (uid, item_id):
`n_org = sum(is_organic==1)`, `n_rec = sum(is_organic==0)`, `last_ts = max(ts)`. Then anti-join the net-disliked pairs.

### 3.6 Confidence transform
ALS rating `r = log1p(n_org + w · n_rec)`, and only rows with `r > 0` are kept. Spark then uses confidence `c = 1 + alpha · r` and preference `p = 1[r>0]`.
- **Full:** w = 1. **DW-0.5:** w = 0.5. **Organic-only:** w = 0. Under w = 0, pairs with `n_org = 0` have r = 0 and drop out, so this scenario is exactly the organic-only model.
- Why log1p: per-pair replay counts in music are extremely heavy-tailed, and raw counts let a few obsessively replayed pairs dominate the loss. [HKV] recommends log scaling. The down-weighting stays meaningful under log1p.
- Optional sanity run `full_bin`: r = 1 for every pair, as in [CODE]'s binary iALS. Use it only if the Full model's official-variant NDCG is far from 0.0407.

### 3.7 Items, ids, catalog
- **No min-support filter.** ALS can handle long-tail items (rank-64 factors for 934 k items is about 240 MB). Filtering would change the coverage denominator relative to [P], and it would remove exactly the tail we audit.
- **Catalog `I_phase`** = distinct items in that phase's Full `train_pairs` (after dislike removal). It is the denominator for Coverage and Gini in **every** scenario of that phase, so scenarios are comparable.
  - The organic-only model has no factors for rec-only items, so it cannot recommend them. That is a real effect of the scenario, and it is reported.
- **Ids.** Spark reads parquet UINT32 as LongType, so `uid` and `item_id` stay `long` in every table. ALS needs int32, so `index_ids` assigns dense `u ∈ [0, n_users)` and `i ∈ [0, |I|)` with `row_number() over (order by id) - 1`. The maps are stored. Recommendations are mapped back to raw ids. Dense indices also make the NumPy scoring in §5 a plain matrix product.
- **Users** = distinct uid in train_pairs. Every scenario uses the Full-phase index. Users with no organic pairs get no factors from the w = 0 model and fall back to MostPop (§5).

### 3.8 Processed outputs
```
data/processed/
  ingest_report.json        # counts, ts unit, null counts, uid/item max, per (event_type, is_organic) counts
  splits.json               # Split objects for val & test
  listen_plus/              # uid long, item_id long, ts int, is_organic tinyint   (all time, ~25–35 M rows)
  feedback/                 # uid, item_id, ts, event_type, is_organic           (like/dislike/unlike/undislike)
  {val,test}/
    train_pairs/            # uid, item_id, u, i, n_org, n_rec, last_ts
    users/                  # uid, u, n_profile, n_profile_org, arp_profile, arp_profile_org
    items/                  # item_id, i, pop, pop_org, pop_rec, n_ev, n_ev_org, phi, pop_rank, is_head
    targets/                # uid, item_id, n_ev, n_ev_org, is_org, in_train
```

---

## 4. Evaluation targets

- **Target window:** Listen+ events in the phase's target window, restricted to users in that phase's `users` table, so there are no cold users. Group by (uid, item_id):
  - `n_ev` = number of events
  - `n_ev_org` = organic events
  - `is_org = n_ev_org > 0`
  - `in_train` = the pair is in train_pairs (a repeat)
- **T_all(u)** = all target items of u. **T_org(u)** = items with `is_org = 1` (at least one organic Listen+ that day). Sets are **unique items** for the clean metrics.
- **Users evaluated:**
  - "all" metric: users with |T_all| ≥ 1.
  - "organic" metric: users with |T_org| ≥ 1. Users with no organic target are excluded only from the organic metric.
  - Each (scenario, target) row reports `n_users`.
- **Items not in the catalog stay in T.** They count in |T| and can never be hit, as in [CODE]. Log their share.
- **Seen items are NOT excluded, from either candidates or targets.** This follows [CODE].
  - (a) It is the only way to compare with 0.0407.
  - (b) In music, re-recommending known tracks is legitimate, because personalized mixes contain them, and repeat consumption is the dominant behaviour.
  - Consequence: absolute accuracy is dominated by repeats. Part of the all-vs-organic gap may come from repeats rather than from the old recommender, because rec-driven listens may be more or less repeat-heavy than organic ones. We therefore always report `share_in_train` for T_all and for T_org (`audit.target_diagnostics`), so the reader can separate the two effects.
  - A "novel-only" evaluation is stretch task T12.

---

## 5. Recommendation generation at scale

**Decision:** shuffle-free distributed scoring with `mapInPandas`. Item factors are broadcast as one float32 NumPy matrix, and user factors are repartitioned into 4 partitions.
- Inside each task, the function iterates over Arrow batches in user blocks of 128:
  - `S = U_blk @ V.T` (128 × |I|)
  - `idx = np.argpartition(-S, k, axis=1)[:, :k]`, then sort those k
  - yield `(u, i, rank 1..k, score)`
- Then join to the users/items maps to restore raw `uid`/`item_id`, and write `data/recs/{phase}/{run_id}/`.
- **Cost.** 10 k × 934 k × 64 × 2 ≈ 1.2 TFLOP, which takes about 1–3 min on 4 cores.
- **Memory per worker.** About 0.24 GB for V at rank 64 (0.48 GB at rank 128) plus 128 × 934 k × 4 B ≈ 0.48 GB of scores, so roughly 1 GB per worker and 4 GB total.
- **Output.** K = 100 rows per user, which is 1 M rows. Full on the test phase uses K = `K_CAND` = 500 (5 M rows), because the re-ranker needs candidates. Full@100 is that list's first 100.
- **Why not `recommendForUserSubset` as the main path.** Spark's implementation cross-joins blocks and emits a per-block top-k, then aggregates. For 10 k × 934 k at k = 100 that is about 2×10⁸ intermediate rows and gigabytes of shuffle per model.
- **We still run it once** (`crosscheck_with_spark`, 200 users, Full model). It checks correctness (mean top-100 overlap ≥ 0.99; ties may differ) and gives a timing comparison for the report.
- **Missing users.** Users without a user factor (only possible for w = 0) get the MostPop list via `fill_missing_users`. The count is logged and must be under 1 % of users, otherwise flag it.
- Baselines produce the same schema:
  - **Random:** uniform without replacement from I, numpy seed 42 per user.
  - **MostPop:** global top-K by `pop`, ties broken by `n_ev` then `item_id`.
  - **MostPop-org:** top-K by `pop_org`. It is the non-personalised analogue of the organic-only model, and costs about 10 lines.

---

## 6. Metrics (exact)

Notation: R_u@k = the user's top-k list; T_u = the target set (unique items); h_u@k = |R_u@k ∩ T_u|; U_eval = evaluated users; I = phase catalog; n_users_train = |users|.

**Popularity**
- `pop(i)` = number of distinct users with a Listen+ pair on i in the phase's Full train_pairs, i.e. pair count.
- `phi(i) = pop(i) / n_users_train ∈ (0, 1]`.

Why distinct users: pair count is what ALS sees, it is robust to single-user replay storms, and it is the standard notion in [A17]/[A19]. Event counts (`n_ev`) are kept for RQ1.

### 6.1 Accuracy (binary relevance, macro-averaged over U_eval)
- `DCG@k(u) = Σ_{r=1..k} 1[R_u[r] ∈ T_u] / log2(r+1)`
- `IDCG@k(u) = Σ_{r=1..min(|T_u|,k)} 1 / log2(r+1)`
- `NDCG@k = mean_u DCG@k(u) / IDCG@k(u)`
- `Recall@k = mean_u h_u@k / min(|T_u|, k)`. This matches the current [CODE] Recall. Without the min, Recall@10 is meaningless for users with many targets.

### 6.2 Beyond-accuracy (over U_eval of that target)
- `Coverage@k = |∪_u R_u@k| / |I|` (as in [P]).
- `Gini@k` (exposure). `e_i` = number of users with i in R_u@k, for every i ∈ I including zeros. Sort ascending as e_(1) ≤ … ≤ e_(n), n = |I|:
  `Gini = Σ_j (2j − n − 1) e_(j) / (n Σ_j e_(j))`.
  Implementation: the n0 zero items occupy positions 1..n0 and contribute 0, so compute only over the nonzero items with `j = n0 + ascending rank`.
- `ARP@k = mean_u (1/k) Σ_{i∈R_u@k} phi(i)` [A17].
- **Head/tail.** Sort I by pop descending (tie: item_id). Head H = the first h items, where h is the smallest rank with `cumsum(pop) ≥ 0.20 · Σ pop`. Tail = I \ H. Stored as `items.is_head`.
  `APLT@k = mean_u |R_u@k ∩ Tail| / k` [A17].
- **Popularity Lift** (group-level GAP, [A19]): `PL@k = (ARP@k − ARP_prof) / ARP_prof`, where `ARP_prof = mean_{u∈U_eval} mean_{i∈P_u} phi(i)` and P_u = u's Full train_pairs items.
  Group-level averaging avoids division blow-ups for niche users. The profile is the same for all scenarios, so lifts are comparable.
- `PL_input@k`: the same formula, with P_u restricted to the pairs the model actually trained on (organic pairs for w = 0, all pairs otherwise). It answers "amplifies beyond its own input" (RQ2).
- Compute all bias metrics at k = 10 (primary, what users see) and k = 100. Re-ranking can change @10 and @100 because it draws from 500 candidates (§9).

Reported metric set: `ndcg@10, ndcg@100, recall@10, recall@100, coverage@10, coverage@100, gini@10, gini@100, arp@10, arp@100, aplt@10, aplt@100, poplift@10, poplift@100, poplift_input@10`.

### 6.3 Per-user output
Write per-user `ndcg@10, recall@10, recall@100, arp@10, aplt@10` to `results/per_user/{phase}/{run_id}.parquet` with columns (uid, target, …). This enables the paired bootstrap in T10.

### 6.4 "official" variant (sanity check only; Full, MostPop, Random, test phase, target=all)
Same as clean, but |T_u| := Σ n_ev, the target list with duplicates as in [CODE]. It is used in IDCG and in the recall denominator. Hits stay binary. Report it next to the paper's numbers, and state that the published figures may also reflect the micro-NDCG/recall bug documented in [CODE]. Expect the same order of magnitude, not equality.

Implementation: all metrics are Spark DataFrame ops. recs ⨝ targets on (uid, item_id) gives hits with rank. Then groupBy uid for DCG/hits, and groupBy item_id for exposure. `tests/test_metrics.py` checks them against a hand-computed toy example (3 users, 6 items).

---

## 7. Hyperparameter search (Full only, val phase, select by NDCG@10 on T_all; tie-break Recall@100)

Stage A (6 fits): `rank=64, maxIter=10, regParam ∈ {0.01, 0.1, 1.0} × alpha ∈ {1, 10}`.
Stage B (2 fits), starting from the best A setting: one with `rank=128`, one with `alpha=40`.

The final setting is then frozen for Full, DW-0.5, Organic-only and full_bin.
- **Why this grid.** Under log1p, r ∈ [0.69, ~6], so alpha ∈ {1, 10, 40} spans confidence ratios from about 7× to about 240×. Spark regularization is scaled by per-row rating counts (ALS-WR), so 0.01–1 brackets sensible values. rank = 64 matches [CODE].
- **Expected runtime.** About 10 M train pairs, rank 64, 8 × 8 blocks, 4 cores gives roughly 30–60 s per iteration, so **5–12 min per fit**, plus 2–3 min for scoring and metrics. 8 fits ≈ 1.5–2 h. Run it overnight with `caffeinate`.
- **Cut rule.** If a single fit takes more than 20 min, drop Stage B and run alpha ∈ {1, 10} × reg ∈ {0.1, 1.0} only.

---

## 8. RQ1 data-audit outputs (whole dataset, all time; `03_rq1_audit.py`)

Tables (`results/tables/`):
1. `rq1_concentration.csv`. Rows: {listen_plus, like} × {organic, rec, all}. Columns:
   - n_events, n_items_with_≥1, share_of_events
   - **Gini** over the union catalog of that event type (items with any event; zeros included, so organic and rec share the same n)
   - **top-1 % item share** (share of events captured by the top 1 % of union-catalog items, ranked by that row's counts)
   - share of events on head items (head from all-events counts)
   - mean item popularity of consumed items (event-weighted)
2. `rq1_overlap.csv`: Jaccard of the top-1000 items by organic vs rec Listen+ counts; Spearman correlation of organic and rec counts over union items.
3. `rq1_user_organic_share.csv`: quantiles (min, p10, p25, median, p75, p90, max) of per-user organic share of Listen+ events; Spearman correlation of organic share with user activity; count of users with 0 organic Listen+.
4. `rq1_targets.csv` (per phase): n_users, n_target_pairs, share organic, share in_train, for T_all and T_org; share of targets not in the catalog.
5. `ingest_report.json` totals: % rec-driven among all listens and among likes. Compare with 48.7 % and 42.3 % for the 5B data [P].

Figures (`figures/`):
- `rq1_lorenz.png`: Lorenz curves, organic vs rec Listen+ (plus likes, dashed).
- `rq1_longtail.png`: log-log item rank vs count, organic vs rec.
- `rq1_user_organic_share.png`: histogram plus ECDF.

---

## 9. Re-ranking

Candidates are the Full model's top-500 (`K_CAND`) per user, test phase. For each user:
- `s_norm = (s − min_u s) / (max_u s − min_u s)` over the user's 500 candidates
- `p_norm(i) = log1p(pop(i)) / log1p(max pop)` ∈ [0, 1]
- `s' = s_norm − λ · p_norm`, then take the top-100 by s'. Ties are broken by original rank.

λ ∈ {0.25, 0.5, 1.0}. Both terms lie in [0, 1], so λ = 1 means popularity is as important as relevance.
- **[deviation] from "re-rank top-100".** Re-ranking within the top-100 leaves Recall@100, Coverage@100 and all @100 bias metrics unchanged by construction. With 500 candidates every metric can move, at negligible cost (5 M rows).
- Acceptance: λ = 0 reproduces Full@100 exactly.

---

## 10. Reproducibility and logging

- **Seeds.** ALS `seed=42`; Random numpy seed 42; all orderings in Spark windows carry explicit tie-breakers (id).
  - Single seed for all scenarios, which is a time constraint. Variance comes from the per-user paired bootstrap (T10, 1000 resamples, 95 % CI of Δ vs Full).
  - Stretch: seeds {41, 43} for Full and Organic-only.
- **run_id:** `{model}_r{rank}_reg{reg}_a{alpha}_it{iter}_w{w}[_lam{λ}]`, or `random`, `mostpop`, `mostpop_org`.
- **`results/metrics.csv`** has one row per (phase, run_id, target, metric, k, variant). Columns:
  `phase, run_id, scenario, model, w, lam, rank, reg, alpha, max_iter, seed, target, variant, metric, k, value, n_users, created_at`.
  `scenario ∈ {random, mostpop, mostpop_org, full, dw_0.5, organic, full_bin, rerank_0.25, rerank_0.5, rerank_1.0}`; `target ∈ {all, organic}`; `variant ∈ {clean, official}`.
- **`results/runs.jsonl`** has one JSON line per `perf.step`:
  `{run_ts, script, step, app_id, wall_s, rows_in, rows_out, out_path, out_bytes, params}`.
  At the end of each script, `summarize_event_log(app_id)` appends per-step `{n_jobs, n_stages, n_tasks, executor_run_s, input_bytes, shuffle_read_bytes, shuffle_write_bytes, memory_spill_bytes, disk_spill_bytes}`. It parses `SparkListenerJobStart.Properties["spark.jobGroup.id"]` and the stage/task-end events of `logs/spark-events/{app_id}`.
- **Final report table:** stage × {wall time, data in/out sizes, shuffle bytes}.
- **Idempotency.** Every write uses mode `overwrite`, and each script skips a stage whose output exists unless `--force` is passed.

---

## 11. Task breakdown

★ = minimum set for real results by **Tue 2026-12-08** (T0–T6 on the test phase, with `ALS_DEFAULT`, no tuning yet).

| # | Week | Files | Inputs → Outputs | Acceptance checks |
|---|---|---|---|---|
| ★T0 Scaffold | W1 (Dec 4–5) | `Makefile`, `src/fbloop/{__init__,config,spark,perf,results}.py`, add `pytest` to requirements | — → session + logs | `get_spark` prints Spark 4.x, Java 17; tiny job runs; a file appears in `logs/spark-events/`; `perf.step` writes a line to `runs.jsonl`; `summarize_event_log` returns ≥1 row |
| ★T1 Ingest | W1 (Dec 5) | `ingest.py`, `scripts/01_ingest.py` | raw parquet → `listen_plus/`, `feedback/`, `ingest_report.json` | total rows ≈ 47.8 M (log exact); listen = 46,467,212, like = 881,456, dislike = 107,776; 10,000 uids; 934,057 items (log, note if it differs); ts unit = seconds, all ts % 5 == 0, max_ts ∈ [25,913,600, 26,000,000); is_organic ∈ {0,1}; max uid, item_id < 2³¹ (log); Listen+ count and share logged; null played_ratio on listens = 0 (log) |
| ★T2 Splits & pairs | W1 (Dec 6) | `split.py`, `interactions.py`, `scripts/02_build_splits.py` | `listen_plus`, `feedback` → `splits.json`, `{val,test}/{train_pairs,users,items,targets}` | max train ts < train_end; target ts within window; target uids ⊆ users; u and i contiguous from 0; Σ(n_org+n_rec) = Listen+ train events − events of removed pairs; head pop mass ∈ [0.20, 0.20 + max single-item share]; n disliked pairs removed, n pairs, \|I\| and n users logged for both phases |
| ★T3 RQ1 audit | W1 (Dec 6–7) | `audit.py`, `plots.py` (RQ1 part), `scripts/03_rq1_audit.py` | `listen_plus`, `feedback`, `test/targets` → §8 tables + 3 figures | Gini ∈ [0,1]; top-1 % share ∈ [0.01, 1]; organic + rec event counts = all; user shares ∈ [0,1]; rec share of listens printed next to 48.7 % |
| ★T4 Metrics | W1 (Dec 6) | `metrics.py`, `tests/test_metrics.py` | recs, targets, items, users → metric dict + per-user DF | pytest passes on the hand-computed toy; oracle recs (R_u = T_u padded) give NDCG = Recall = 1; Gini of uniform exposure = 0; Gini of a single item = 1 − 1/n; official variant ≤ clean for recall |
| ★T5 Baselines | W1 (Dec 7) | `baselines.py`, `scripts/04_baselines.py` | `test/*` (and `val/*`) → `data/recs/{phase}/{random,mostpop,mostpop_org}`, metric rows | 100 rows per user with unique items; MostPop Coverage@100 = 100/\|I\|; Random NDCG@10 ≈ 0 (< 0.001); MostPop official-variant NDCG@10 in the 0.01–0.03 range (paper 0.0186 with decay) |
| ★T6 ALS Full | W1 (Dec 7–8) | `als.py`, `recommend.py`, `scripts/06_train_scenarios.py --phase test --scenarios full --params default` | `test/train_pairs` → factors, `data/recs/test/<full>` (K = 500), metric rows | n user factors = n users, n item factors = \|I\|; 500 unique items per user, scores non-increasing; crosscheck overlap ≥ 0.99; NDCG@10 (all) > MostPop; official-variant NDCG@10 within 0.5×–2× of 0.0407 (outside that range: run `full_bin` and check §12); fit time and scoring time in runs.jsonl |
| T7 Tuning | W2 (Dec 9–11) | `scripts/05_tune_als.py` | `val/*` → 8 runs in metrics.csv (phase = val), `results/tables/tuning.csv`, best params written to `results/best_als.json` | all 8 rows present; best params logged; cut rule applied if needed |
| T8 Scenarios | W2 (Dec 11–14) | `06_train_scenarios.py --phase test --scenarios full dw_0.5 organic [full_bin]` | `test/*` + `best_als.json` → recs + metrics for both targets | organic-only trains only on n_org > 0 pairs (row count = #pairs with n_org > 0); fallback users < 1 %; all 15 metrics × 2 targets present per run |
| T9 Re-rank | W2 (Dec 14–15) | `rerank.py`, `scripts/07_rerank.py` | Full top-500 + `items` → `data/recs/test/rerank_*` + metrics | λ = 0 equals Full@100 exactly; ARP@10 is non-increasing in λ; 100 unique items per user |
| T10 Report | W3 (Dec 16–20) | `plots.py` (rest), `scripts/08_report.py` | metrics.csv, per_user, runs.jsonl → `results/tables/{main_all,main_organic,sanity_vs_paper,perf}.csv`, `figures/{pareto_all,pareto_organic,gap_all_vs_organic,poplift_bars}.png` | Pareto plot: x = PopLift@10 (lower is better), y = NDCG@10, one panel per target, Pareto-optimal points connected; bootstrap 95 % CIs for ΔNDCG@10 and ΔPopLift@10 vs Full; perf table lists every step |
| T11 Write-up | W3 (Dec 20–25) | report | — | — |
| T12 (stretch) | W3 | `metrics.py` flag `exclude_seen` | Full, organic | novel-only eval: drop in_train items from candidates (needs K+\|P_u\| candidates; use the K = 500 list) and from targets |

Dependencies: T0 → T1 → T2 → {T3, T5, T6}; T4 → {T5, T6}; T2(val) → T7 → T8 → T9 → T10.
T6 may use `ALS_DEFAULT` before tuning: those test-phase numbers are "preliminary, untuned" and get replaced after T8. No leakage, because tuning uses only the val phase.

---

## 12. Verify on real data first (run in T1/T2 and paste into ingest_report)

1. `printSchema()`: uid/item_id/timestamp read as LongType (UINT32), is_organic as ShortType, played_ratio_pct as IntegerType, event_type as string. If event_type arrives as a dictionary or enum type Spark cannot read, cast it in pyarrow once and rewrite.
2. Row counts per event_type × is_organic; unlike and undislike counts (unpublished).
3. Timestamp unit (§3.1): min, max, % 5; events per day in the last 3 days; the test-day row count is non-trivial (expect roughly 47.8 M / 300 ≈ 150 k events).
4. played_ratio_pct among listens: null count, share ≥ 50, share > 100; distribution quantiles.
5. max(uid), max(item_id) < 2³¹ (informational, since we index anyway).
6. Exact duplicate rows (same uid, item, ts, event_type): count them, keep them (they are real repeat events).
7. Test phase: n users with ≥1 Listen+ target; n with ≥1 organic target; share of targets in_train; share not in the catalog.
8. train_pairs: count; quantiles of n_org + n_rec; share of pairs with n_org = 0 (this is the share organic-only loses).
9. Number of users with zero organic train pairs, i.e. the w = 0 fallback count.

## 13. Risks and fallbacks

| Risk | Signal | Fallback |
|---|---|---|
| Driver OOM / heavy spill in ALS | `OutOfMemoryError`, spill bytes in event log | numUserBlocks = numItemBlocks = 16; driver memory 8g with the scoring step run in a separate process; rank 64 max |
| Python worker OOM in top-K | worker crash | user_block 64; K_CAND 300; rank ≤ 64 |
| ALS too slow (>20 min/fit) | runs.jsonl | maxIter 8; grid cut rule (§7); fit on 8 blocks with `intermediateStorageLevel=MEMORY_AND_DISK_SER` |
| StackOverflow in ALS | lineage error | checkpointInterval 3 (checkpoint dir already set) |
| `/tmp` or disk fills | spark-tmp size | `spark.local.dir` is in the project; clean `data/spark-tmp`, `data/checkpoints` between runs |
| Gini saturates near 1 for every model (\|I\| = 934 k vs ≤ 100 k slots) | differences only in the 4th decimal | still report it (4 decimals), but make Coverage, APLT and PopLift the primary bias evidence |
| Full ALS far from 0.0407 | official variant outside 0.5×–2× | run `full_bin` (binary, as in [CODE]); check that targets are not deduplicated in the official variant; check the split constants; document the residual gap (Spark vs implicit, no Optuna, paper metric bug) |
| Large organic-only data loss (many rec-only users) | check #9 > 1 % | keep the MostPop fallback but report its share; also report metrics on users with factors |
| One-day test is noisy | wide CIs | paired bootstrap; report n_users; do not claim differences whose CI includes 0 |
| Same hyperparameters unfair to w < 1 (rating scale shrinks) | — | accepted by design (isolates data effect); mention in limitations |
| Mac sleeps / laptop needed during runs | — | `caffeinate -i make tune`; stages are idempotent and resumable |

## 14. Expected runtimes (4 cores, rough)
Ingest 2–4 min · splits/pairs both phases 3–5 min · RQ1 2–3 min · baselines < 2 min · one ALS fit 5–12 min · top-K scoring 1–3 min (K = 500: about 3 min) · metrics < 1 min per run · tuning about 2 h · scenarios about 45 min · re-rank < 5 min.
