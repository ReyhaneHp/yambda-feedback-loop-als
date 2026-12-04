from pyspark.sql import SparkSession, functions as F

spark = (
    SparkSession.builder.master("local[4]")
    .appName("smoke_test")
    .config("spark.driver.memory", "8g")
    .config("spark.sql.shuffle.partitions", "64")
    .getOrCreate()
)
spark.sparkContext.setLogLevel("ERROR")

df = spark.read.parquet("data/raw/yambda/flat/50m/multi_event.parquet")
df.printSchema()
print("rows:", df.count())
df.groupBy("event_type").count().orderBy("event_type").show()
df.groupBy("is_organic").count().orderBy("is_organic").show()
df.groupBy("event_type", "is_organic").count().orderBy("event_type", "is_organic").show()
df.agg(F.min("timestamp").alias("ts_min"), F.max("timestamp").alias("ts_max")).show()
df.agg(
    F.min("played_ratio_pct").alias("prp_min"),
    F.max("played_ratio_pct").alias("prp_max"),
    F.sum(F.col("played_ratio_pct").isNull().cast("int")).alias("prp_nulls"),
    F.sum((F.col("played_ratio_pct") > 100).cast("int")).alias("prp_gt_100"),
).show()
df.agg(
    F.countDistinct("uid").alias("distinct_uid"),
    F.countDistinct("item_id").alias("distinct_item_id"),
).show()
spark.stop()
