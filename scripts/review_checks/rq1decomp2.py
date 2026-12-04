import numpy as np, pandas as pd
ROOT="/Users/rey/University/First Semester/Big Data/Project/"
P=ROOT+"data/processed/test/"
tp=pd.read_parquet(P+"train_pairs",columns=["uid","item_id","n_org","n_rec"])
it=pd.read_parquet(P+"items",columns=["item_id","phi","is_head"])
tp=tp.merge(it,on="item_id"); tp["is_head"]=tp.is_head.astype(float)
for wname,wo,wr in [("event-weighted",tp.n_org,tp.n_rec),("pair-weighted",(tp.n_org>0).astype(int),(tp.n_rec>0).astype(int))]:
    for m in ("is_head","phi"):
        d=pd.DataFrame({"uid":tp.uid,"no":wo,"nr":wr,"ho":wo*tp[m],"hr":wr*tp[m]}).groupby("uid").sum()
        po=d.ho.sum()/d.no.sum(); pr=d.hr.sum()/d.nr.sum()
        b=d[(d.no>0)&(d.nr>0)]; xo=b.ho/b.no; xr=b.hr/b.nr; w_o=b.no/b.no.sum(); w_r=b.nr/b.nr.sum()
        cf=(w_o*xr).sum(); po_b=(w_o*xo).sum(); pr_b=(w_r*xr).sum()
        m5=(d.no>=5)&(d.nr>=5); dd=(d.ho/d.no-d.hr/d.nr)[m5]
        print(f"{wname:14s} {m:7s} pooled org {po:.4f} rec {pr:.4f} gap(rec-org) {pr-po:+.4f}; within {cf-po_b:+.4f} composition {pr_b-cf:+.4f}; "
              f"per-user(>=5/5) median(org-rec) {dd.median():+.4f} mean {dd.mean():+.4f} n={m5.sum()}")
