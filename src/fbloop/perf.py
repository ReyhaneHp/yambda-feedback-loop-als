"""Step timing, run log (runs.jsonl) and Spark event-log summarisation (section 10)."""
import json
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

import pandas as pd
import pyarrow as pa

from .config import PATHS

RUNS = PATHS.results / "runs.jsonl"


def dir_size_bytes(path: Path) -> int:
    path = Path(path)
    if path.is_file():
        return path.stat().st_size
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) if path.exists() else 0


def _append(rec: dict) -> None:
    RUNS.parent.mkdir(parents=True, exist_ok=True)
    with RUNS.open("a") as f:
        f.write(json.dumps(rec, default=str) + "\n")


@contextmanager
def step(name: str, spark, **meta) -> Iterator[dict]:
    """Time a step under a Spark job group; caller may set rows_in/rows_out/out_path on the yielded dict."""
    info: dict = {}
    spark.sparkContext.setJobGroup(name, name)
    t0 = time.time()
    try:
        yield info
    finally:
        wall = time.time() - t0
        out = info.get("out_path")
        _append(dict(
            run_ts=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            script=Path(sys.argv[0]).name, step=name, app_id=spark.sparkContext.applicationId,
            wall_s=round(wall, 2), rows_in=info.get("rows_in"), rows_out=info.get("rows_out"),
            out_path=str(out) if out else None, out_bytes=dir_size_bytes(out) if out else None,
            extra=info.get("extra"), params=meta))
        spark.sparkContext.setJobGroup("", "")


CHECKS = PATHS.results / "checks.jsonl"


def check(step_name: str, name: str, value, passed: bool) -> bool:
    """Record an acceptance check in results/checks.jsonl ({script, step, check, value, pass}) and print it."""
    if hasattr(value, "item"):
        value = value.item()
    passed = bool(passed)
    CHECKS.parent.mkdir(parents=True, exist_ok=True)
    with CHECKS.open("a") as f:
        f.write(json.dumps(dict(script=Path(sys.argv[0]).name, step=step_name, check=name, value=value,
                                **{"pass": passed}), default=str) + "\n")
    print(f"CHECK [{'PASS' if passed else 'FAIL'}] {step_name} / {name} = {value}", flush=True)
    return passed


def _lines(path: Path) -> Iterator[str]:
    """Yield event-log lines; handles a single file or a rolling v2 directory, plain or zstd."""
    files = sorted(path.glob("events_*"), key=lambda p: int(p.name.split("_")[1])) if path.is_dir() else [path]
    for fp in files:
        if fp.suffix == ".zstd":
            with pa.CompressedInputStream(pa.OSFile(str(fp)), "zstd") as s:
                text = s.readall().decode()
            yield from text.splitlines()
        else:
            with fp.open() as f:
                yield from f


def summarize_event_log(app_id: str) -> pd.DataFrame:
    """Per job-group totals from logs/spark-events/{app_id}[.inprogress]."""
    d = PATHS.logs / "spark-events"
    path = next((p for p in (d / app_id, d / f"{app_id}.inprogress", d / f"eventlog_v2_{app_id}",
                              d / f"eventlog_v2_{app_id}.inprogress") if p.exists()), None)
    if path is None:
        return pd.DataFrame()
    stage_group: dict[int, str] = {}
    agg: dict[str, dict] = {}
    seen_jobs: set[int] = set()
    seen_stages: dict[str, set] = {}

    def row(g):
        return agg.setdefault(g, dict(n_jobs=0, n_stages=0, n_tasks=0, executor_run_s=0.0, input_bytes=0,
                                      shuffle_read_bytes=0, shuffle_write_bytes=0,
                                      memory_spill_bytes=0, disk_spill_bytes=0))

    for line in _lines(path):
        if '"SparkListenerJobStart"' in line:
            e = json.loads(line)
            g = (e.get("Properties") or {}).get("spark.jobGroup.id", "") or "(none)"
            r = row(g)
            if e["Job ID"] not in seen_jobs:
                seen_jobs.add(e["Job ID"])
                r["n_jobs"] += 1
            for sid in e["Stage IDs"]:
                stage_group[sid] = g
                seen_stages.setdefault(g, set()).add(sid)
        elif '"SparkListenerTaskEnd"' in line:
            e = json.loads(line)
            g = stage_group.get(e["Stage ID"])
            m = e.get("Task Metrics")
            if g is None or not m:
                continue
            r = row(g)
            r["n_tasks"] += 1
            r["executor_run_s"] += m["Executor Run Time"] / 1000
            r["input_bytes"] += m["Input Metrics"]["Bytes Read"]
            sr = m["Shuffle Read Metrics"]
            r["shuffle_read_bytes"] += sr["Remote Bytes Read"] + sr["Local Bytes Read"]
            r["shuffle_write_bytes"] += m["Shuffle Write Metrics"]["Shuffle Bytes Written"]
            r["memory_spill_bytes"] += m["Memory Bytes Spilled"]
            r["disk_spill_bytes"] += m["Disk Bytes Spilled"]
    for g, s in seen_stages.items():
        agg[g]["n_stages"] = len(s)
    df = pd.DataFrame.from_dict(agg, orient="index").rename_axis("step").reset_index()
    return df


def log_event_summary(app_id: str) -> pd.DataFrame:
    """Append the event-log summary of an app to runs.jsonl (call after spark.stop())."""
    df = summarize_event_log(app_id)
    for rec in df.to_dict("records"):
        _append(dict(kind="event_log", app_id=app_id, **rec))
    return df
