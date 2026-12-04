import numpy as np, pandas as pd, pyarrow.dataset as ds, pyarrow.compute as pc, pyarrow as pa
R = "/Users/rey/University/First Semester/Big Data/Project/"
P = R + "data/processed/test/"
tg = pd.read_parquet(P + "targets")
rng = np.random.default_rng(0)
eval_u = np.sort(tg.uid.unique()); samp = rng.choice(eval_u, 1000, replace=False)
tp = ds.dataset(P + "train_pairs", format="parquet").to_table(
    columns=["uid", "item_id", "n_org", "n_rec", "last_ts"], filter=ds.field("uid").isin(pa.array(samp))).to_pandas()
print("sample pairs", len(tp), "mean profile size", round(len(tp) / 1000, 1))
recs = ds.dataset(R + "data/recs/test/als_r64_reg0.1_a10_it10_w1", format="parquet").to_table(
    filter=(ds.field("rank") <= 100) & ds.field("uid").isin(pa.array(samp))).to_pandas()
seen = recs.merge(tp[["uid", "item_id"]].assign(s=1), on=["uid", "item_id"], how="left")
print("ALS share of top-10 recs already in profile:", round(seen[seen["rank"] <= 10].s.notna().mean(), 3),
      " top-100:", round(seen.s.notna().mean(), 3))
idc = np.concatenate([[0], np.cumsum(1 / np.log2(np.arange(2, 102)))])
def ndcg(rl, T, k=10):
    tsz = T.groupby("uid").size()
    r = rl[(rl["rank"] <= k) & rl.uid.isin(tsz.index)].merge(T[["uid", "item_id"]].assign(h=1.0), on=["uid", "item_id"], how="left").fillna({"h": 0})
    r["d"] = r.h / np.log2(r["rank"] + 1)
    g = r.groupby("uid").agg(d=("d", "sum"), h=("h", "sum")).reindex(tsz.index).fillna(0)
    m = np.minimum(tsz, k)
    return round((g.d / idc[m.values]).mean(), 5), round((g.h / m).mean(), 5)
def toplist(key):
    d = tp.sort_values(["uid"] + key, ascending=[True] + [False] * len(key))
    d["rank"] = d.groupby("uid").cumcount() + 1
    return d[d["rank"] <= 100][["uid", "item_id", "rank"]]
tp["n"] = tp.n_org + tp.n_rec
base = {"ALS full": recs, "PersonalPop (n desc)": toplist(["n", "last_ts"]), "Recency (last_ts desc)": toplist(["last_ts"]),
        "PersonalPop-org (n_org)": toplist(["n_org", "last_ts"])}
T = tg[tg.uid.isin(samp)]
for name, rl in base.items():
    print(f"{name:26s} all ndcg@10,recall@10={ndcg(rl, T)}  organic={ndcg(rl, T[T.is_org])}  rec-only={ndcg(rl, T[~T.is_org])}  "
          f"recall@100 all={ndcg(rl, T, 100)[1]}")
