"""Result-row writer, run ids and hyper-parameter sets (section 10, CHANGES_v2 B5)."""
import fcntl
import json
import os
import warnings
from contextlib import contextmanager

import pandas as pd

from .config import PATHS

METRIC_COLS = ["phase", "eval_mode", "run_id", "hp_set", "scenario", "model", "w", "lam", "rank", "reg", "alpha",
               "max_iter", "seed", "sub_seed", "target", "variant", "metric", "k", "value", "n_users", "created_at"]
LOCK = PATHS.results / ".metrics.lock"
METRICS = PATHS.results / "metrics.csv"


def run_id(model: str, **params) -> str:
    """e.g. run_id('als', rank=64, reg=0.1, alpha=10, it=10, w=0.5) -> 'als_r64_reg0.1_a10_it10_w0.5'."""
    if not params:
        return model
    keys = [("rank", "r"), ("reg", "reg"), ("alpha", "a"), ("it", "it"), ("w", "w"), ("lam", "lam")]
    parts = [f"{abbr}{params[k]:g}" if isinstance(params[k], float) else f"{abbr}{params[k]}"
             for k, abbr in keys if k in params]
    return "_".join([model, *parts])


def hp_run_id(hp: dict, w: float, **kw) -> str:
    return run_id("als", rank=int(hp["rank"]), reg=float(hp["regParam"]), alpha=float(hp["alpha"]),
                  it=int(hp["maxIter"]), w=float(w), **kw)


def hp_sets() -> dict[str, dict]:
    """H1 = val-best (best_als.json); H2 = best alpha=10 fit of tuning.csv (omitted if H1 already has alpha=10)."""
    h1 = json.loads((PATHS.results / "best_als.json").read_text())
    out = {"H1": h1}
    if float(h1["alpha"]) != 10.0:
        t = pd.read_csv(PATHS.results / "tables" / "tuning.csv")
        t = t[t.alpha == 10.0].sort_values(["ndcg10_all", "recall100_all"], ascending=False).iloc[0]
        out["H2"] = dict(rank=int(t["rank"]), regParam=float(t.regParam), alpha=float(t.alpha), maxIter=int(t.maxIter))
    return out


def extra_hp_sets() -> dict[str, dict]:
    """Extra Full-only test points on the HP frontier (REVIEW_2 c.3)."""
    return {"H3": dict(rank=64, regParam=0.1, alpha=40.0, maxIter=10),
            "H4": dict(rank=128, regParam=0.1, alpha=10.0, maxIter=10)}


@contextmanager
def _locked():
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN)


def read_metrics() -> pd.DataFrame:
    """metrics.csv with eval_mode (default 'repeat') and hp_set columns guaranteed."""
    if not METRICS.exists():
        return pd.DataFrame(columns=METRIC_COLS)
    d = pd.read_csv(METRICS)
    if "eval_mode" not in d:
        d["eval_mode"] = "repeat"
    d["eval_mode"] = d["eval_mode"].fillna("repeat")
    if "hp_set" not in d:
        d["hp_set"] = None
    if "sub_seed" not in d:
        d["sub_seed"] = None
    return d[METRIC_COLS]


def replace_metrics(rows: list[dict]) -> None:
    """Atomically (flock) drop old rows with the same (phase, run_id, eval_mode) and append `rows`."""
    new = pd.DataFrame([{c: r.get(c) for c in METRIC_COLS} for r in rows], columns=METRIC_COLS)
    keys = set(zip(new.phase, new.run_id, new.eval_mode))
    with _locked():
        d = read_metrics()
        drop = [k in keys for k in zip(d.phase, d.run_id, d.eval_mode)]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            out = pd.concat([d[[not x for x in drop]], new], ignore_index=True)
        tmp = METRICS.with_suffix(".tmp")
        out.to_csv(tmp, index=False)
        os.replace(tmp, METRICS)
