import numpy as np, pandas as pd, os, glob
ROOT="/Users/rey/University/First Semester/Big Data/Project/"
P=ROOT+"data/processed/test/"; RC=ROOT+"data/recs/test/"; M=ROOT+"data/models/test/"
users=pd.read_parquet(P+"users"); items=pd.read_parquet(P+"items",columns=["item_id","i","pop","pop_org","phi"])
tp=pd.read_parquet(P+"train_pairs",columns=["uid","item_id","n_org","n_rec"])
key=lambda d: pd.Series(d.uid.to_numpy().astype(np.int64)*(1<<32)+d.item_id.to_numpy().astype(np.int64))
seen=pd.Index(key(tp))
# 1 novel masking
for d in sorted(glob.glob(RC+"*__novel")):
    r=pd.read_parquet(d,columns=["uid","item_id","rank"])
    n_seen=seen.isin(key(r)).sum() if False else pd.Index(key(r)).isin(seen).sum()
    g=r.groupby("uid").item_id.agg(["size","nunique"])
    print(os.path.basename(d), "rows",len(r),"users",len(g),"seen",n_seen,"sizes",sorted(g["size"].unique())[:3], "dup",(g["size"]!=g["nunique"]).sum())
# 2 full_sub sample
fs=pd.read_parquet(P+"full_sub_pairs",columns=["uid","item_id","n_org","n_rec"])
ku=fs.groupby("uid").size()
exp=users.set_index("uid").n_profile_org
print("full_sub rows",len(fs),"sum n_profile_org",exp.sum(),"users mismatch",(ku.reindex(exp.index,fill_value=0)!=exp).sum())
print("full_sub subset of tp:",pd.Index(key(fs)).isin(seen).all(), "dups", key(fs).duplicated().sum())
print("full_sub share pairs with n_org>0:",(fs.n_org>0).mean().round(4),"tp share:",(tp.n_org>0).mean().round(4))
# per-user expected share check
# 3 rating scale
org=tp[tp.n_org>0]
r_org=np.log1p(org.n_org); r_sub=np.log1p(fs.n_org+fs.n_rec); r_full=np.log1p(tp.n_org+tp.n_rec)
print("mean r organic %.3f full_sub %.3f full %.3f; median %.3f %.3f %.3f"%(r_org.mean(),r_sub.mean(),r_full.mean(),r_org.median(),r_sub.median(),r_full.median()))
# 4 catalog
for rid in ["als_r128_reg0.1_a1_it10_w1","als_r128_reg0.1_a1_it10_w0","als_r128_reg0.1_a1_it10_w1_sub"]:
    n=pd.read_parquet(M+rid+"/item_factors",columns=["i"]).shape[0]; nu=pd.read_parquet(M+rid+"/user_factors",columns=["u"]).shape[0]
    print(rid,"item factors",n,round(n/len(items),4),"user factors",nu)
print("items in fs",fs.item_id.nunique(),"items with pop_org>0",(items.pop_org>0).sum())
# overlap of item catalogs organic vs full_sub
ci_org=set(org.item_id.unique()); ci_sub=set(fs.item_id.unique())
print("catalog org",len(ci_org),"sub",len(ci_sub),"both",len(ci_org&ci_sub))
# item-volume concentration: share of pairs on head items
head=set(pd.read_parquet(P+"items",columns=["item_id","is_head"]).query("is_head").item_id)
for nm,d in [("organic",org),("full_sub",fs),("full",tp)]:
    print(nm,"pairs",len(d),"head-pair share",round(d.item_id.isin(head).mean(),4),"mean phi",round(d.item_id.map(items.set_index('item_id').phi).mean(),5))
# 5 fallback users identical lists
for suf in ["","__novel"]:
    a=pd.read_parquet(RC+"als_r128_reg0.1_a1_it10_w0"+suf); b=pd.read_parquet(RC+"als_r128_reg0.1_a1_it10_w1_sub"+suf)
    fbu=users[users.n_profile_org==0].uid
    A=a[a.uid.isin(fbu)].sort_values(["uid","rank"]); Bb=b[b.uid.isin(fbu)].sort_values(["uid","rank"])
    mp=pd.read_parquet(RC+"mostpop_org"+suf); MP=mp[mp.uid.isin(fbu)].sort_values(["uid","rank"])
    print("fallback",suf,"n users",A.uid.nunique(),"organic==full_sub lists",(A.item_id.values[:len(Bb)]==Bb.item_id.values).all() and len(A)==len(Bb),
          "== mostpop_org@100", (A[A["rank"]<=100].item_id.values==MP[MP["rank"]<=100].item_id.values).all())
