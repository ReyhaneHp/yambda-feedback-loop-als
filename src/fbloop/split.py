"""Global-temporal split boundaries (section 3.2)."""
import logging
from dataclasses import dataclass

from .config import DAY, GAP, TEST_START

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Split:
    phase: str
    train_end: int      # train: ts < train_end
    target_start: int   # target: target_start <= ts < target_end
    target_end: int


def compute_splits(max_ts: int) -> dict[str, Split]:
    """{'val': ..., 'test': ...}; falls back to a data-derived test start if max_ts < TEST_START."""
    test_start = TEST_START
    if max_ts < test_start:
        test_start = max_ts + 5 - DAY
        log.warning("max_ts %s < official TEST_START; using %s (not comparable with the paper)", max_ts, test_start)
    val_start = test_start - GAP - DAY
    return {
        "val": Split("val", val_start - GAP, val_start, test_start - GAP),
        "test": Split("test", test_start - GAP, test_start, max_ts + 1),
    }
