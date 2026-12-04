"""Random, MostPop and MostPop-organic recommenders (section 5). Output schema: uid, item_id, rank, score."""
import numpy as np
import pandas as pd
from pyspark.sql import DataFrame, SparkSession, Window, functions as F

from .config import SEED

_OUT = "uid long, item_id long, rank int, score double"


def random_recs(spark: SparkSession, users: DataFrame, items: DataFrame, k: int, seed: int = SEED,
                train_pairs: DataFrame | None = None) -> DataFrame:
    """k items per user, uniform without replacement from the catalog; rng seeded per user by (seed, uid).

    With `train_pairs` (novel mode) the sample is drawn from I \\ P_u."""
    ids = np.sort(np.array([r[0] for r in items.select("item_id").collect()], dtype=np.int64))
    bc = spark.sparkContext.broadcast(ids)

    def f(it):
        v = bc.value
        for pdf in it:
            uids, out = pdf["uid"].to_numpy(), []
            seen_ = pdf["seen"].to_numpy() if "seen" in pdf else None
            for j, u in enumerate(uids):
                cand = v
                if seen_ is not None:
                    keep = np.ones(len(v), bool)
                    keep[np.searchsorted(v, np.asarray(seen_[j], dtype=np.int64))] = False
                    cand = v[keep]
                pick = np.random.default_rng([seed, int(u)]).choice(len(cand), size=k, replace=False)
                out.append(pd.DataFrame({"uid": u, "item_id": cand[pick], "rank": np.arange(1, k + 1, dtype=np.int32),
                                         "score": 0.0}))
            yield pd.concat(out, ignore_index=True)

    u = users.select("uid")
    if train_pairs is not None:
        u = u.join(train_pairs.groupBy("uid").agg(F.collect_list("item_id").alias("seen")), "uid", "left")
    return u.mapInPandas(f, _OUT)


def mostpop_list(spark: SparkSession, items: DataFrame, k: int, col: str = "pop") -> DataFrame:
    """Global top-k (item_id, rank, score): by `col`, ties by event count then item_id."""
    tie = "n_ev_org" if col == "pop_org" else "n_ev"
    top = items.orderBy(F.desc(col), F.desc(tie), "item_id").limit(k).select("item_id", F.col(col).cast("double").alias("score")).collect()
    return spark.createDataFrame([(r.item_id, j + 1, r.score) for j, r in enumerate(top)],
                                 "item_id long, rank int, score double")


def mostpop_recs(spark: SparkSession, users: DataFrame, items: DataFrame, k: int, col: str = "pop") -> DataFrame:
    """col='pop' -> MostPop, col='pop_org' -> MostPop-organic; same list for every user."""
    return users.select("uid").crossJoin(F.broadcast(mostpop_list(spark, items, k, col))) \
        .select("uid", "item_id", "rank", "score")


def mostpop_novel_recs(spark, users: DataFrame, items: DataFrame, train_pairs: DataFrame, k: int,
                       col: str = "pop") -> DataFrame:
    """Novel MostPop: rank-1 factors (user = 1, item = pop/pop_org) through the masked top-k scorer; ties by item index."""
    from .recommend import topk_from_factors
    uf = users.select("u", F.array(F.lit(1.0).cast("float")).alias("features"))
    vf = items.select("i", F.array(F.col(col).cast("float")).alias("features"))
    return topk_from_factors(spark, uf, vf, k, users, items, train_pairs=train_pairs, exclude_seen=True,
                             exact_ties=True)


def recency_recs(spark, train_pairs: DataFrame, users: DataFrame, items: DataFrame, k: int) -> DataFrame:
    """Top-k train pairs by last_ts desc (ties: n_org+n_rec desc, item_id); padded with MostPop (pop) if < k pairs."""
    w = Window.partitionBy("uid").orderBy(F.desc("last_ts"), F.desc(F.col("n_org") + F.col("n_rec")), "item_id")
    top = (train_pairs.withColumn("rn", F.row_number().over(w)).filter(F.col("rn") <= k)
           .select("uid", "item_id", F.col("rn").alias("rank")).cache())
    have = top.groupBy("uid").agg(F.count("*").alias("m"))
    short = users.select("uid").join(have, "uid", "left").fillna(0, subset=["m"]).filter(F.col("m") < k)
    pop = mostpop_list(spark, items, 2 * k, "pop").select("item_id", F.col("rank").alias("prank"))
    pad = (short.crossJoin(F.broadcast(pop)).join(top.select("uid", "item_id"), ["uid", "item_id"], "left_anti")
           .withColumn("rn", F.row_number().over(Window.partitionBy("uid").orderBy("prank")))
           .withColumn("rank", F.col("m") + F.col("rn")).filter(F.col("rank") <= k)
           .select("uid", "item_id", "rank"))
    return (top.unionByName(pad).withColumn("rank", F.col("rank").cast("int"))
            .withColumn("score", -F.col("rank").cast("double")).select("uid", "item_id", "rank", "score"))


def fill_missing_users(recs: DataFrame, users: DataFrame, fallback) -> tuple[DataFrame, int]:
    """Give users absent from recs the fallback list. Returns (recs, n_missing).

    fallback: a list DataFrame (item_id, rank, score) shared by all users, or a callable(missing_users) returning
    per-user recs (uid, item_id, rank, score) (used for the masked novel fallback)."""
    missing = users.select("uid").join(recs.select("uid").distinct(), "uid", "left_anti").cache()
    n = missing.count()
    if n == 0:
        return recs, 0
    if callable(fallback):
        fill = fallback(missing).select("uid", "item_id", "rank", "score")
    else:
        fill = missing.crossJoin(F.broadcast(fallback)).select("uid", "item_id", "rank", "score")
    return recs.select("uid", "item_id", "rank", "score").unionByName(fill), n
