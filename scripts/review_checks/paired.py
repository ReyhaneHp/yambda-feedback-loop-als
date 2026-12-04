import sys, numpy as np, pandas as pd, pyarrow.dataset as ds
R = "/Users/rey/University/First Semester/Big Data/Project/"
P = R + "data/processed/test/"
tg = pd.read_parquet(P + "targets")
idc = np.concatenate([[0], np.cumsum(1 / np.log2(np.arange(2, 102)))])
both = set(tg[tg.is_org].uid) & set(tg[~tg.is_org].uid)
for run in sys.argv[1:]:
    recs = ds.dataset(R + f"data/recs/test/{run}", format="parquet").to_table(filter=ds.field("rank") <= 10).to_pandas()
    res = {}
    for lab, T in (("org", tg[tg.is_org]), ("rec", tg[~tg.is_org]), ("org_rep", tg[tg.is_org & tg.in_train]), ("rec_rep", tg[~tg.is_org & tg.in_train]),
                   ("org_nov", tg[tg.is_org & ~tg.in_train]), ("rec_nov", tg[~tg.is_org & ~tg.in_train])):
        T = T[T.uid.isin(both)]
        tsz = T.groupby("uid").size()
        r = recs[recs.uid.isin(tsz.index)].merge(T[["uid", "item_id"]].assign(h=1.0), on=["uid", "item_id"], how="left").fillna({"h": 0})
        r["d"] = r.h / np.log2(r["rank"] + 1)
        g = r.groupby("uid").agg(d=("d", "sum"), h=("h", "sum")).reindex(tsz.index).fillna(0)
        m = np.minimum(tsz, 10)
        res[lab] = dict(n=len(tsz), mean_T=round(tsz.mean(), 1), ndcg10=round((g.d / idc[m.values]).mean(), 5),
                        prec10=round((g.h / 10).mean(), 5), recall10=round((g.h / m).mean(), 5))
    print(run, "users with both org & rec targets:", len(both))
    for k, v in res.items(): print("  ", k, v)
s = tg.groupby("is_org").agg(n=("uid", "size"), in_train=("in_train", "mean"), n_ev=("n_ev", "mean"))
print(s)
