"""All constants and paths (see docs/ARCHITECTURE.md section 1)."""
from dataclasses import dataclass
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Paths:
    root: Path
    raw: Path
    processed: Path
    models: Path
    recs: Path
    results: Path
    figures: Path
    logs: Path


PATHS = Paths(
    root=_ROOT,
    raw=_ROOT / "data/raw/yambda/flat/50m/multi_event.parquet",
    processed=_ROOT / "data/processed",
    models=_ROOT / "data/models",
    recs=_ROOT / "data/recs",
    results=_ROOT / "results",
    figures=_ROOT / "figures",
    logs=_ROOT / "logs",
)

DAY = 86_400
GAP = 1_800
OFFICIAL_LAST_TS = 26_000_000
TEST_START = OFFICIAL_LAST_TS - DAY  # 25_913_600
LISTEN_PLUS_MIN_PCT = 50
KS = (10, 100)
K_REC = 100
K_CAND = 500
SEED = 42
HEAD_MASS = 0.20

ALS_FIXED = dict(implicitPrefs=True, nonnegative=False, numUserBlocks=8, numItemBlocks=8,
                 checkpointInterval=5, seed=SEED, coldStartStrategy="drop")
ALS_DEFAULT = dict(rank=64, regParam=0.1, alpha=10.0, maxIter=10)

# Stage A (6 fits); Stage B overrides are applied to the best Stage-A setting.
ALS_GRID = [dict(rank=64, regParam=reg, alpha=a, maxIter=10)
            for reg in (0.01, 0.1, 1.0) for a in (1.0, 10.0)]
ALS_STAGE_B = [dict(rank=128), dict(alpha=40.0)]

DW_WEIGHTS = (1.0, 0.5, 0.0)  # Full, DW-0.5, Organic-only
RERANK_LAMBDAS = (0.25, 0.5, 1.0)

PHASES = ("val", "test")
