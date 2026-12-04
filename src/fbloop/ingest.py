"""Raw Yambda parquet -> typed Listen+ / feedback event tables (section 3)."""
import logging

from pyspark.sql import DataFrame, functions as F

from .config import DAY, LISTEN_PLUS_MIN_PCT, OFFICIAL_LAST_TS, PATHS, TEST_START

log = logging.getLogger(__name__)
FEEDBACK_TYPES = ["like", "dislike", "unlike", "undislike"]


def read_raw(spark) -> DataFrame:
    """Raw events with event_type as string and uid/item_id/timestamp as long."""
    df = spark.read.parquet(str(PATHS.raw))
    return df.withColumn("event_type", F.col("event_type").cast("string"))


def check_timestamp_unit(df) -> str:
    """Return 'seconds' after validating the unit (section 3.1); raise on anything else."""
    r = df.agg(F.max("timestamp").alias("mx"), F.min("timestamp").alias("mn"),
               F.sum((F.col("timestamp") % 5 != 0).cast("int")).alias("nd5")).first()
    if r.mx > 20_000_000 and r.nd5 == 0:
        unit = "seconds"
    elif 4_500_000 <= r.mx <= 5_300_000:
        raise ValueError("timestamps look like 5-second bins; multiply by 5 upstream")
    else:
        raise ValueError(f"unrecognised timestamp unit: max={r.mx}, not_div5={r.nd5}")
    assert r.mx <= OFFICIAL_LAST_TS, r.mx  # official LAST_TIMESTAMP is inclusive (see IMPLEMENTATION_NOTES)
    log.info("timestamp unit=%s min=%s max=%s (%.2f days)", unit, r.mn, r.mx, r.mx / DAY)
    return unit


def build_event_tables(df) -> tuple[DataFrame, DataFrame]:
    """(listen_plus[uid,item_id,ts,is_organic], feedback[uid,item_id,ts,event_type,is_organic])."""
    base = [F.col("uid"), F.col("item_id"), F.col("timestamp").cast("int").alias("ts"),
            F.col("is_organic").cast("tinyint").alias("is_organic")]
    lp = (df.filter((F.col("event_type") == "listen") & (F.col("played_ratio_pct") >= LISTEN_PLUS_MIN_PCT))
          .select(*base))
    fb = (df.filter(F.col("event_type").isin(FEEDBACK_TYPES))
          .select(base[0], base[1], base[2], F.col("event_type"), base[3]))
    return lp, fb


def ingest_report(df) -> dict:
    """Counts and checks for sections 11 (T1) and 12."""
    rep: dict = {"schema": df._jdf.schema().treeString()}
    g = df.agg(
        F.count("*").alias("rows"), F.min("timestamp").alias("min_ts"), F.max("timestamp").alias("max_ts"),
        F.sum((F.col("timestamp") % 5 != 0).cast("int")).alias("ts_not_div5"),
        F.max("uid").alias("max_uid"), F.max("item_id").alias("max_item_id"),
        F.countDistinct("uid").alias("n_uid"), F.countDistinct("item_id").alias("n_items"),
        F.sum(F.col("is_organic").isNull().cast("int")).alias("is_organic_null"),
        F.sum((~F.col("is_organic").isin(0, 1)).cast("int")).alias("is_organic_not_01"),
    ).first().asDict()
    rep.update(g)
    rep["max_ts_days"] = g["max_ts"] / DAY
    rep["ts_unit"] = check_timestamp_unit(df)
    rep["max_uid_lt_2_31"] = g["max_uid"] < 2**31
    rep["max_item_id_lt_2_31"] = g["max_item_id"] < 2**31
    rows = df.groupBy("event_type", "is_organic").count().collect()
    rep["counts_event_type_x_organic"] = {f"{r.event_type}|{r.is_organic}": r["count"] for r in rows}
    ev = {}
    for r in rows:
        ev[r.event_type] = ev.get(r.event_type, 0) + r["count"]
    rep["counts_event_type"] = ev
    days = (df.groupBy((F.floor(F.col("timestamp") / DAY)).alias("day")).count().orderBy(F.desc("day")).limit(3).collect())
    rep["events_last3_days"] = {int(r.day): r["count"] for r in days}
    rep["test_day_events_all"] = df.filter(F.col("timestamp") >= TEST_START).count()

    li = df.filter(F.col("event_type") == "listen")
    p = F.col("played_ratio_pct")
    l = li.agg(F.count("*").alias("n"), F.sum(p.isNull().cast("int")).alias("null"),
               F.sum((p >= LISTEN_PLUS_MIN_PCT).cast("int")).alias("ge50"),
               F.sum((p > 100).cast("int")).alias("gt100"),
               F.sum(((p >= LISTEN_PLUS_MIN_PCT) & (F.col("is_organic") == 0)).cast("int")).alias("lp_rec"),
               F.sum((F.col("is_organic") == 0).cast("int")).alias("rec")).first()
    qs = [0.0, .05, .1, .25, .5, .75, .9, .95, 1.0]
    rep["listen"] = dict(n=l.n, played_ratio_null=l["null"], listen_plus=l.ge50, listen_plus_share=l.ge50 / l.n,
                         gt100=l.gt100, gt100_share=l.gt100 / l.n,
                         quantiles=dict(zip(map(str, qs), li.stat.approxQuantile("played_ratio_pct", qs, 0.001))))
    rep["rec_share_of_listens"] = l.rec / l.n
    rep["rec_share_of_listen_plus"] = l.lp_rec / l.ge50
    lk = rep["counts_event_type_x_organic"]
    rep["rec_share_of_likes"] = lk.get("like|0", 0) / ev["like"]
    rep["n_exact_duplicate_rows"] = g["rows"] - df.select("uid", "item_id", "timestamp", "event_type").distinct().count()
    return rep
