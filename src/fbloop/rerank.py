"""Popularity-penalised re-ranking of the Full top-K_CAND candidates (section 9)."""
import math

from pyspark.sql import DataFrame, Window, functions as F


def rerank(cands: DataFrame, items: DataFrame, lam: float, k_out: int = 100) -> DataFrame:
    """cands(uid,item_id,rank,score) -> uid,item_id,rank,score (score = s'), top k_out by s' = s_norm - lam*p_norm.

    s_norm is min-max over each user's candidates (0 if all scores equal); p_norm = log1p(pop)/log1p(max pop).
    Ties are broken by the original rank.
    """
    max_pop = items.agg(F.max("pop")).first()[0]
    pn = items.select("item_id", (F.log1p(F.col("pop").cast("double")) / F.lit(math.log1p(max_pop))).alias("pn"))
    uw = Window.partitionBy("uid")
    d = (cands.join(pn, "item_id")
         .withColumn("lo", F.min("score").over(uw)).withColumn("hi", F.max("score").over(uw))
         .withColumn("sn", F.when(F.col("hi") > F.col("lo"),
                                  (F.col("score") - F.col("lo")) / (F.col("hi") - F.col("lo"))).otherwise(0.0))
         .withColumn("s2", F.col("sn") - F.lit(lam) * F.col("pn")))
    w = Window.partitionBy("uid").orderBy(F.desc("s2"), "rank")
    return (d.withColumn("r2", F.row_number().over(w)).filter(F.col("r2") <= k_out)
            .select("uid", "item_id", F.col("r2").cast("int").alias("rank"), F.col("s2").alias("score")))
