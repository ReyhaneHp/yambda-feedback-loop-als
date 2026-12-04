import numpy as np, pandas as pd, sys
ROOT="/Users/rey/University/First Semester/Big Data/Project/"
P=ROOT+"data/processed/test/"; RC=ROOT+"data/recs/test/"
items=pd.read_parquet(P+"items",columns=["item_id","i","phi","is_head","pop","pop_org"])
users=pd.read_parquet(P+"users")
tgt=pd.read_parquet(P+"targets")
tp=pd.read_parquet(P+"train_pairs",columns=["uid","item_id","n_org","n_rec"])
print("users",len(users),"items",len(items),"tp",len(tp),"targets",len(tgt))
L=1/np.log2(np.arange(2,102))
IDCG=np.concatenate([[0],np.cumsum(L)])
phi=items.set_index("item_id").phi
def evaluate(rid, target="all", novel=False, k=10):
    r=pd.read_parquet(RC+rid+("__novel" if novel else ""),columns=["uid","item_id","rank"])
    t=tgt
    if novel: t=t[~t.in_train]
    if target=="organic": t=t[t.is_org]
    elif target=="rec": t=t[t.n_ev>t.n_ev_org]
    tsz=t.groupby("uid").size()
    ev=tsz.index
    r=r[(r["rank"]<=k)&r.uid.isin(ev)]
    hit=r.merge(t[["uid","item_id"]].assign(h=1),on=["uid","item_id"],how="left").fillna({"h":0})
    hit["d"]=hit.h/np.log2(hit["rank"]+1)
    dcg=hit.groupby("uid").d.sum().reindex(ev,fill_value=0)
    nd=(dcg/IDCG[np.minimum(tsz,k).values]).mean()
    hit["phi"]=hit.item_id.map(phi).fillna(0)
    arp=(hit.groupby("uid").phi.sum()/k).reindex(ev,fill_value=0)
    prof=users.set_index("uid").arp_profile.reindex(ev)
    pl=arp.mean()/prof.mean()-1
    return nd, pl, len(ev), arp, prof, (hit.groupby("uid").d.sum().reindex(ev,fill_value=0)/IDCG[np.minimum(tsz,k).values])
H1="als_r128_reg0.1_a1_it10_w1"
out={}
for rid,name in [(H1,"full"),(H1.replace("w1","w0"),"organic"),(H1+"_sub","full_sub"),(H1+"_lam1","rerank_1")]:
    for nov in (True,False):
        nd,pl,n,arp,prof,ndu=evaluate(rid,"all",nov)
        out[(name,nov)]=(arp,prof,ndu)
        print(f"{name:9s} novel={nov} ndcg@10={nd:.5f} poplift@10={pl:.4f} n={n}")
nd,pl,n,*_=evaluate(H1.replace("w1","w0"),"organic",True); print("organic novel/organic ndcg",round(nd,5),n)
nd,pl,n,*_=evaluate(H1,"organic",True); print("full novel/organic ndcg",round(nd,5),n)
def dpl(a,b):
    A,pa,_=out[(a,True)];Bb,pb,_=out[(b,True)]
    return A.mean()/pa.mean()-Bb.mean()/pb.mean()
print("novel/all dPopLift organic-full",round(dpl("organic","full"),4),"full_sub-full",round(dpl("full_sub","full"),4),
      "organic-full_sub",round(dpl("organic","full_sub"),4),"rerank1-full",round(dpl("rerank_1","full"),4))
# bootstrap organic - full_sub
A,p,_=out[("organic",True)];Bb,_,_=out[("full_sub",True)]
idx=np.random.default_rng(42).integers(0,len(A),size=(1000,len(A)))
a,b,pp=A.values,Bb.reindex(A.index).values,p.values
d=a[idx].mean(1)/pp[idx].mean(1)-b[idx].mean(1)/pp[idx].mean(1)
print("organic-full_sub boot CI",np.percentile(d,[2.5,97.5]).round(3))
