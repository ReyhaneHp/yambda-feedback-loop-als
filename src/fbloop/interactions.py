"""Train pairs, targets, id indexing and item/user statistics (sections 3-6)."""
from pyspark.sql import DataFrame, Window, functions as F

from .config import HEAD_MASS
from .split import Split


def listen_pairs(lp: DataFrame, s: Split) -> DataFrame:
    """Listen+ train events aggregated per (uid, item_id) before dislike removal."""
    return (lp.filter(F.col("ts") < s.train_end).groupBy("uid", "item_id")
            .agg(F.sum(F.when(F.col("is_organic") == 1, 1).otherwise(0)).cast("int").alias("n_org"),
                 F.sum(F.when(F.col("is_organic") == 0, 1).otherwise(0)).cast("int").alias("n_rec"),
                 F.max("ts").alias("last_ts")))


def disliked_pairs(fb: DataFrame, s: Split) -> DataFrame:
    """Pairs whose net state at train end is disliked (last dislike after last undislike)."""
    g = (fb.filter((F.col("ts") < s.train_end) & F.col("event_type").isin("dislike", "undislike"))
         .groupBy("uid", "item_id")
         .agg(F.max(F.when(F.col("event_type") == "dislike", F.col("ts"))).alias("d"),
              F.max(F.when(F.col("event_type") == "undislike", F.col("ts"))).alias("ud")))
    return g.filter(F.col("d") > F.coalesce(F.col("ud"), F.lit(-1))).select("uid", "item_id")


def train_pairs(lp: DataFrame, fb: DataFrame, s: Split) -> DataFrame:
    """uid,item_id,n_org,n_rec,last_ts with net-disliked pairs removed."""
    return listen_pairs(lp, s).join(disliked_pairs(fb, s), ["uid", "item_id"], "left_anti")


def index_ids(pairs: DataFrame) -> tuple[DataFrame, DataFrame]:
    """Dense 0-based indices: users(uid,u), items(item_id,i)."""
    def idx(col, name):
        d = pairs.select(col).distinct()
        return d.withColumn(name, (F.row_number().over(Window.orderBy(col)) - 1).cast("int"))
    return idx("uid", "u"), idx("item_id", "i")


def item_stats(pairs: DataFrame, items_idx: DataFrame) -> DataFrame:
    """Popularity (distinct users = pair count), phi, popularity rank and head flag (section 6)."""
    n_users = pairs.select("uid").distinct().count()
    st = (pairs.groupBy("item_id")
          .agg(F.count("*").alias("pop"),
               F.sum((F.col("n_org") > 0).cast("int")).alias("pop_org"),
               F.sum((F.col("n_rec") > 0).cast("int")).alias("pop_rec"),
               F.sum(F.col("n_org") + F.col("n_rec")).alias("n_ev"),
               F.sum("n_org").alias("n_ev_org")))
    st = items_idx.join(st, "item_id")
    st = st.withColumn("phi", F.col("pop") / F.lit(n_users))
    w = Window.orderBy(F.desc("pop"), "item_id")
    st = st.withColumn("pop_rank", F.row_number().over(w))
    total = st.agg(F.sum("pop")).first()[0]
    st = st.withColumn("cum_before", F.sum("pop").over(w.rowsBetween(Window.unboundedPreceding, -1)))
    st = st.withColumn("is_head", F.coalesce(F.col("cum_before"), F.lit(0)) < HEAD_MASS * total)
    return st.drop("cum_before")


def user_stats(pairs: DataFrame, users_idx: DataFrame, items: DataFrame) -> DataFrame:
    """Profile size and mean item popularity (ARP) of each user's profile, all pairs and organic pairs."""
    p = pairs.join(items.select("item_id", "phi"), "item_id")
    st = p.groupBy("uid").agg(
        F.count("*").alias("n_profile"),
        F.sum((F.col("n_org") > 0).cast("int")).alias("n_profile_org"),
        F.avg("phi").alias("arp_profile"),
        F.avg(F.when(F.col("n_org") > 0, F.col("phi"))).alias("arp_profile_org"))
    return users_idx.join(st, "uid")


def targets(lp: DataFrame, s: Split, users: DataFrame, pairs: DataFrame) -> DataFrame:
    """Per (uid,item) Listen+ target rows in the window, restricted to train users."""
    t = (lp.filter((F.col("ts") >= s.target_start) & (F.col("ts") < s.target_end))
         .join(users.select("uid"), "uid")
         .groupBy("uid", "item_id")
         .agg(F.count("*").alias("n_ev"), F.sum("is_organic").cast("long").alias("n_ev_org")))
    seen = pairs.select("uid", "item_id").withColumn("in_train", F.lit(True))
    return (t.withColumn("is_org", F.col("n_ev_org") > 0)
            .join(seen, ["uid", "item_id"], "left")
            .withColumn("in_train", F.coalesce(F.col("in_train"), F.lit(False))))


def als_input(pairs: DataFrame, users, items, w: float, binary: bool = False) -> DataFrame:
    """u,i,r with r = log1p(n_org + w*n_rec) (or 1 if binary); only r > 0."""
    if "u" not in pairs.columns:
        pairs = pairs.join(users.select("uid", "u"), "uid").join(items.select("item_id", "i"), "item_id")
    r = F.log1p(F.col("n_org") + F.lit(w) * F.col("n_rec"))
    out = pairs.withColumn("r", r).filter(F.col("r") > 0)
    if binary:
        out = out.withColumn("r", F.lit(1.0))
    return out.select("u", "i", F.col("r").cast("float").alias("r"))


def full_sub_pairs(pairs: DataFrame, users: DataFrame, seed: int = 42) -> DataFrame:
    """Volume-matched control: per user a uniform random subsample of k_u = #pairs with n_org > 0 of all train pairs."""
    w = Window.partitionBy("uid").orderBy(F.rand(seed))
    return (pairs.join(users.select("uid", F.col("n_profile_org").alias("k_u")), "uid")
            .withColumn("_rn", F.row_number().over(w)).filter(F.col("_rn") <= F.col("k_u")).drop("_rn", "k_u"))
