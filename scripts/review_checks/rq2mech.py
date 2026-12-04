import numpy as np, pandas as pd
ROOT="/Users/rey/University/First Semester/Big Data/Project/"
P=ROOT+"data/processed/test/"; PU=ROOT+"results/per_user/test/"
tp=pd.read_parquet(P+"train_pairs",columns=["uid","item_id","n_org","n_rec"])
fs=pd.read_parquet(P+"full_sub_pairs",columns=["uid","item_id"])
it=pd.read_parquet(P+"items",columns=["item_id","phi"]).set_index("item_id").phi
users=pd.read_parquet(P+"users").set_index("uid")
org_in=tp[tp.n_org>0].assign(phi=lambda d:d.item_id.map(it)).groupby("uid").phi.mean()
sub_in=fs.assign(phi=lambda d:d.item_id.map(it)).groupby("uid").phi.mean()
H1="als_r128_reg0.1_a1_it10_w"
fac=users[users.n_profile_org>0].index
for mode in ["__novel",""]:
    a=pd.read_parquet(PU+H1+"0"+mode+".parquet"); b=pd.read_parquet(PU+H1+"1_sub"+mode+".parquet")
    a=a[a.target=="all"].set_index("uid"); b=b[b.target=="all"].set_index("uid")
    j=a[["arp@10","arp_profile"]].join(b[["arp@10"]],rsuffix="_sub",how="inner")
    j=j[j.index.isin(fac)]
    j["d"]=j["arp@10"]-j["arp@10_sub"]
    j["share"]=(users.n_profile_org/users.n_profile).reindex(j.index)
    j["din"]=(org_in-sub_in).reindex(j.index)
    j["q"]=pd.qcut(j.share,4,labels=["Q1 low org","Q2","Q3","Q4 high org"])
    t=j.groupby("q",observed=True).agg(n=("d","size"),dARP=("d","mean"),arp_org=("arp@10","mean"),arp_sub=("arp@10_sub","mean"),
        prof=("arp_profile","mean"),d_input_phi=("din","mean"))
    t["dPopLift"]=t.arp_org/t.prof-t.arp_sub/t.prof
    print("mode",mode or "repeat"); print(t.round(4).to_string())
    print("spearman(dARP, organic share)",round(j.d.rank().corr(j.share.rank()),3),"spearman(dARP, d_input_phi)",round(j.d.rank().corr(j.din.rank()),3))
