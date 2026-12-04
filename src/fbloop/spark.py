"""SparkSession factory (section 2)."""
import os

from pyspark.sql import SparkSession

from .config import PATHS


def get_spark(app_name: str) -> SparkSession:
    """Local[4] session with event logging; BLAS thread limits set before the JVM starts."""
    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[v] = "1"
    for d in (PATHS.logs / "spark-events", PATHS.root / "data/spark-tmp", PATHS.root / "data/checkpoints"):
        d.mkdir(parents=True, exist_ok=True)
    spark = (
        SparkSession.builder.master("local[4]").appName(app_name)
        .config("spark.driver.memory", "6g")
        .config("spark.driver.maxResultSize", "2g")
        .config("spark.sql.shuffle.partitions", "16")
        .config("spark.default.parallelism", "8")
        .config("spark.sql.adaptive.enabled", "true")
        .config("spark.serializer", "org.apache.spark.serializer.KryoSerializer")
        .config("spark.sql.execution.arrow.pyspark.enabled", "true")
        .config("spark.sql.execution.arrow.maxRecordsPerBatch", "2048")
        .config("spark.python.worker.reuse", "true")
        .config("spark.local.dir", str(PATHS.root / "data/spark-tmp"))
        .config("spark.eventLog.enabled", "true")
        .config("spark.eventLog.dir", str(PATHS.logs / "spark-events"))
        .config("spark.sql.parquet.compression.codec", "zstd")
        .config("spark.ui.showConsoleProgress", "false")
        .getOrCreate()
    )
    spark.sparkContext.setCheckpointDir(str(PATHS.root / "data/checkpoints"))
    spark.sparkContext.setLogLevel("WARN")
    return spark
