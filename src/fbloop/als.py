"""Spark ALS fit and factor persistence (sections 3.6, 7)."""
from pathlib import Path

from pyspark.ml.recommendation import ALS, ALSModel
from pyspark.sql import DataFrame

from .config import ALS_FIXED


def fit_als(spark, ratings: DataFrame, params: dict) -> ALSModel:
    """ratings: u,i,r. params: rank, regParam, alpha, maxIter (+ overrides of ALS_FIXED)."""
    return ALS(userCol="u", itemCol="i", ratingCol="r", **{**ALS_FIXED, **params}).fit(ratings)


def save_factors(model: ALSModel, out_dir: Path) -> None:
    out_dir = Path(out_dir)
    model.userFactors.withColumnRenamed("id", "u").write.mode("overwrite").parquet(str(out_dir / "user_factors"))
    model.itemFactors.withColumnRenamed("id", "i").write.mode("overwrite").parquet(str(out_dir / "item_factors"))
