"""T1: raw parquet -> listen_plus/, feedback/, ingest_report.json."""
import argparse
import json
import logging

from fbloop import ingest
from fbloop.config import PATHS
from fbloop.perf import log_event_summary, step
from fbloop.spark import get_spark

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
ap = argparse.ArgumentParser()
ap.add_argument("--force", action="store_true")
args = ap.parse_args()

out = PATHS.processed
out.mkdir(parents=True, exist_ok=True)
spark = get_spark("01_ingest")
df = ingest.read_raw(spark)
lp_path, fb_path = out / "listen_plus", out / "feedback"

if args.force or not lp_path.exists() or not fb_path.exists():
    with step("ingest_write", spark) as s:
        lp, fb = ingest.build_event_tables(df)
        lp.coalesce(8).write.mode("overwrite").parquet(str(lp_path))
        fb.coalesce(2).write.mode("overwrite").parquet(str(fb_path))
        s["out_path"] = out
        s["rows_out"] = spark.read.parquet(str(lp_path)).count() + spark.read.parquet(str(fb_path)).count()

if args.force or not (out / "ingest_report.json").exists():
    with step("ingest_report", spark) as s:
        rep = ingest.ingest_report(df)
        rep["listen_plus_rows_written"] = spark.read.parquet(str(lp_path)).count()
        rep["feedback_rows_written"] = spark.read.parquet(str(fb_path)).count()
        s["rows_in"] = rep["rows"]
        (out / "ingest_report.json").write_text(json.dumps(rep, indent=2, default=str))
    print(json.dumps(rep, indent=2, default=str))

app_id = spark.sparkContext.applicationId
spark.stop()
log_event_summary(app_id)
