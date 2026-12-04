"""Ranking / popularity-bias metrics as pure Spark DataFrame ops (ARCHITECTURE.md section 6)."""
from __future__ import annotations

import math

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

KS = (10, 100)  # local default; config.KS is the same


def _idcg_table(kmax: int):
    """Array literal a[m] = sum_{r=1..m} 1/log2(r+1), m = 0..kmax."""
    a = [0.0]
    for r in range(1, kmax + 1):
        a.append(a[-1] + 1.0 / math.log2(r + 1))
    return F.array(*[F.lit(x) for x in a])


def _gini(exposure: DataFrame, n: int) -> float:
    """Gini of per-item exposure over n catalog items (zero items implied: n0 = n - #nonzero).

    Nonzero items are grouped by exposure value e (count c), so positions j = n0+cum+1 .. n0+cum+c
    share the same e and sum_j (2j-n-1) has a closed form; the window only sees distinct e values.
    """
    g = exposure.groupBy("e").agg(F.count("*").alias("c"))
    n_nz = g.agg(F.coalesce(F.sum("c"), F.lit(0))).first()[0]
    w = Window.orderBy("e").rowsBetween(Window.unboundedPreceding, -1)
    g = g.withColumn("a", F.lit(n - n_nz) + F.coalesce(F.sum("c").over(w), F.lit(0)) + 1)  # first position
    r = g.agg(
        F.sum(F.col("e") * F.col("c") * (2 * F.col("a") + F.col("c") - 1 - (n + 1))).alias("num"),
        F.sum(F.col("e") * F.col("c")).alias("tot"),
    ).first()
    return 0.0 if not r["tot"] else float(r["num"]) / (n * r["tot"])


def evaluate(recs: DataFrame, targets: DataFrame, items: DataFrame, users: DataFrame, *,
             target: str, variant: str = "clean", ks=KS, profile_col: str = "arp_profile",
             novel: bool = False, n_recommendable: int | None = None) -> tuple[dict, DataFrame]:
    """Return (aggregate metric dict, per-user metrics DataFrame).

    target "all" | "organic" (is_org) | "rec" (n_ev > n_ev_org); only users with >= 1 such target are evaluated.
    novel=True keeps only targets with in_train = false (discovery evaluation).
    variant "official": |T_u| = sum of event counts (n_ev; n_ev_org for organic; n_ev - n_ev_org for rec); hits stay binary.
    poplift@k uses users.arp_profile; poplift_input@ks[0] uses users.<profile_col>. Both are group-level ratios
    over the users that HAVE that profile (numerator and denominator averaged over the same users).
    n_recommendable (items with a factor) adds coverage_recommendable@k = |union R| / n_recommendable.
    """
    ks, kmax = tuple(ks), max(ks)
    t = targets.filter(~F.col("in_train").cast("boolean")) if novel else targets
    wcol = None
    if target == "organic":
        t = t.filter(F.col("is_org").cast("boolean"))
        wcol = F.col("n_ev_org")
    elif target == "rec":
        t = t.filter(F.col("n_ev") > F.col("n_ev_org"))
        wcol = F.col("n_ev") - F.col("n_ev_org")
    elif target != "all":
        raise ValueError(target)
    else:
        wcol = F.col("n_ev")
    t = t.select("uid", "item_id", (wcol if variant == "official" else F.lit(1)).cast("double").alias("w"))

    # evaluated users + |T_u| (items outside the catalog stay in |T|)
    pcols = sorted({"arp_profile", profile_col})
    ev = (t.groupBy("uid").agg(F.sum("w").alias("tsz"))
           .join(users.select("uid", *pcols), "uid", "left"))

    # recs of evaluated users, with hit / phi / tail flags
    r = (recs.filter(F.col("rank") <= kmax).join(ev.select("uid"), "uid")
         .join(t.select("uid", "item_id", F.lit(1).alias("hit")), ["uid", "item_id"], "left")
         .join(items.select("item_id", "phi", F.col("is_head").cast("boolean").alias("is_head")), "item_id", "left")
         .select("uid", "item_id", "rank", F.coalesce("hit", F.lit(0)).alias("hit"),
                 F.coalesce("phi", F.lit(0.0)).alias("phi"),
                 (~F.coalesce("is_head", F.lit(False))).cast("int").alias("tail")))

    idcg = _idcg_table(kmax)
    aggs, aggcols = [], []
    for k in ks:
        ik = F.col("rank") <= k
        aggs += [F.sum(F.when(ik, F.col("hit") / F.log2(F.col("rank") + 1))).alias(f"dcg{k}"),
                 F.sum(F.when(ik, F.col("hit"))).alias(f"h{k}"),
                 F.sum(F.when(ik, F.col("phi"))).alias(f"phisum{k}"),
                 F.sum(F.when(ik, F.col("tail"))).alias(f"tail{k}")]
        aggcols += [f"dcg{k}", f"h{k}", f"phisum{k}", f"tail{k}"]
    # users without recs get 0 aggregates; profile columns are NOT filled (B1)
    s = ev.join(r.groupBy("uid").agg(*aggs), "uid", "left").fillna(0.0, subset=aggcols)
    cols = [F.col("uid"), F.lit(target).alias("target")]
    for k in ks:
        m = F.least(F.col("tsz"), F.lit(float(k)))  # min(|T|, k)
        cols += [(F.col(f"dcg{k}") / F.element_at(idcg, m.cast("int") + 1)).alias(f"ndcg@{k}"),
                 (F.col(f"h{k}") / m).alias(f"recall@{k}"),
                 (F.col(f"phisum{k}") / k).alias(f"arp@{k}"),
                 (F.col(f"tail{k}") / k).alias(f"aplt@{k}")]
    per_user = s.select(*cols, *[F.col(c) for c in pcols]).cache()
    metric_cols = [c for c in per_user.columns if "@" in c]

    k0 = ks[0]
    has = lambda pc, k: F.avg(F.when(F.col(pc).isNotNull(), F.col(f"arp@{k}")))
    row = per_user.agg(F.count("*").alias("n"),
                       *[F.avg(c).alias(c) for c in metric_cols],
                       *[has("arp_profile", k).alias(f"_num{k}") for k in ks],
                       F.avg("arp_profile").alias("_den"),
                       has(profile_col, k0).alias("_num_in"), F.avg(profile_col).alias("_den_in")).first().asDict()
    n_items = items.count()
    out = {"n_users": int(row["n"])}
    for k in ks:
        rk = r.filter(F.col("rank") <= k)
        expo = rk.groupBy("item_id").agg(F.count("*").alias("e"))
        cov = rk.select("item_id").distinct().count()
        out[f"coverage@{k}"] = cov / n_items
        if n_recommendable:
            out[f"coverage_recommendable@{k}"] = cov / n_recommendable
        out[f"gini@{k}"] = _gini(expo, n_items)
        for m_ in ("ndcg", "recall", "arp", "aplt"):
            out[f"{m_}@{k}"] = row[f"{m_}@{k}"]
        out[f"poplift@{k}"] = (row[f"_num{k}"] - row["_den"]) / row["_den"]
    out[f"poplift_input@{k0}"] = (row["_num_in"] - row["_den_in"]) / row["_den_in"]
    return out, per_user.select("uid", "target", *metric_cols, "arp_profile")
