# Data — Yambda-50M

The raw dataset is **not committed** to this repository.

| Item | Detail |
|---|---|
| Dataset | Yambda-50M (Yandex Music, 2025) |
| File | `flat/50m/multi_event.parquet` (~367 MB) |
| Source | <https://huggingface.co/datasets/yandex/yambda> |
| Download | `python scripts/download_data.py` (from the repo root) |
| Local path used by the code | `data/raw/multi_event.parquet` (or the path in `configs` / scripts) |
| License | See the Hugging Face dataset card — the dataset has its own license; do not redistribute the raw file without checking it |
| Scale | 47.8M events · 10K users · 934,057 tracks · 301 days |
| Key column | `is_organic` — 1 if the user found the track themselves, 0 if it came from a recommendation |

## What the pipeline does with it

1. Read the Parquet file in PySpark.
2. Keep `listen` events with `played_ratio_pct >= 50` (Listen+).
3. Remove pairs that were disliked and not restored.
4. Aggregate to `(user, item)` pairs with separate organic / rec-driven counts.
5. Build the global temporal split (GTS): 300 days train · 30-min gap · 1 day test.

## Local folders

```text
data/
└── raw/          ← downloaded Parquet (git-ignored)
```

Do not commit `data/raw/`, intermediate Parquet files, or Spark temporary files. The repo `.gitignore` already excludes them.
