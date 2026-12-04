"""Distributed top-K scoring with broadcast item factors via mapInPandas (section 5)."""
import numpy as np
import pandas as pd
from pyspark.sql import DataFrame, functions as F


def topk_from_factors(spark, user_f: DataFrame, item_f: DataFrame, k: int, users: DataFrame, items: DataFrame,
                      user_block: int = 128, train_pairs: DataFrame | None = None, exclude_seen: bool = False,
                      exact_ties: bool = False) -> DataFrame:
    """user_f(u, features), item_f(i, features) -> uid, item_id, rank, score (top-k by dot product).

    Items without factors are not recommendable. Raw ids are restored through the users/items maps.
    exclude_seen: per-user list of seen item indices (collect_list(i) of `train_pairs`) is joined onto the user rows
    and masked (score = -inf) inside each batch before the top-k selection.
    exact_ties: break score ties by item index exactly (used for the popularity baselines).
    """
    tbl = item_f.orderBy("i").toArrow()
    ids = tbl["i"].to_numpy().astype(np.int32)
    V = np.ascontiguousarray(tbl["features"].combine_chunks().flatten().to_numpy(zero_copy_only=False)
                             .reshape(len(ids), -1), dtype=np.float32)
    kk = min(k, len(ids))
    pos = np.full(int(ids.max()) + 1, -1, dtype=np.int64)  # item index -> column of S (-1: no factor)
    pos[ids] = np.arange(len(ids))
    bc = spark.sparkContext.broadcast((ids, V, pos))
    sub_rows = 16  # argpartition works on small row chunks to bound temporary memory
    if exclude_seen:
        seen = train_pairs.groupBy("u").agg(F.collect_list("i").alias("seen"))
        user_f = user_f.join(seen, "u", "left")

    def top(sub):
        part = np.argpartition(-sub, kk - 1, axis=1)[:, :kk]
        sc = np.take_along_axis(sub, part, 1)
        if exact_ties:  # complete the boundary score with the lowest item indices
            for r in range(len(sub)):
                thr = sc[r].min()
                if (sub[r] == thr).sum() > (sc[r] == thr).sum():
                    gt = np.flatnonzero(sub[r] > thr)
                    part[r] = np.concatenate([gt, np.flatnonzero(sub[r] == thr)[:kk - len(gt)]])
            sc = np.take_along_axis(sub, part, 1)
        order = np.stack([np.lexsort((part[r], -sc[r])) for r in range(len(sub))]) if exact_ties \
            else np.argsort(-sc, axis=1, kind="stable")
        return np.take_along_axis(part, order, 1), np.take_along_axis(sc, order, 1)

    def f(it):
        ids_, V_, pos_ = bc.value
        for pdf in it:
            U = np.stack(pdf["features"].to_numpy()).astype(np.float32)
            us = pdf["u"].to_numpy()
            seen_ = pdf["seen"].to_numpy() if exclude_seen else None
            for s in range(0, len(us), user_block):
                S = U[s:s + user_block] @ V_.T
                if exclude_seen:
                    for r in range(S.shape[0]):
                        sv = seen_[s + r]
                        if sv is not None and len(sv):
                            sv = np.asarray(sv, dtype=np.int64)
                            cols = pos_[sv[sv < len(pos_)]]
                            S[r, cols[cols >= 0]] = -np.inf
                for c in range(0, S.shape[0], sub_rows):
                    sub = S[c:c + sub_rows]
                    part, sc = top(sub)
                    n = len(sub)
                    out = pd.DataFrame({"u": np.repeat(us[s + c:s + c + n], kk).astype(np.int32),
                                        "i": ids_[part].ravel(),
                                        "rank": np.tile(np.arange(1, kk + 1, dtype=np.int32), n),
                                        "score": sc.ravel()})
                    yield out[np.isfinite(out["score"])]

    out = user_f.repartition(4).mapInPandas(f, "u int, i int, rank int, score float")
    return (out.join(F.broadcast(users.select("uid", "u")), "u")
            .join(F.broadcast(items.select("item_id", "i")), "i")
            .select("uid", "item_id", "rank", "score"))


def crosscheck_with_spark(model, recs: DataFrame, users: DataFrame, items: DataFrame,
                          n_users: int = 200, k: int = 100) -> float:
    """Mean top-k overlap between our recs (uid,item_id,rank) and ALSModel.recommendForUserSubset on n_users users."""
    spark = recs.sparkSession
    sub = recs.select("uid").distinct().orderBy("uid").limit(n_users).join(users.select("uid", "u"), "uid")
    ours = (recs.filter(F.col("rank") <= k).join(sub, "uid").join(items.select("item_id", "i"), "item_id")
            .groupBy("u").agg(F.collect_set("i").alias("mine")))
    theirs = (model.recommendForUserSubset(sub.select("u"), k)
              .select("u", F.col("recommendations.i").alias("spark")))
    j = ours.join(theirs, "u").select(
        (F.size(F.array_intersect("mine", "spark")) / F.lit(float(k))).alias("ov"))
    return float(j.agg(F.avg("ov")).first()[0])
