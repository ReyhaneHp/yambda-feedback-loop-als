import numpy as np, pandas as pd, pyarrow.dataset as ds
ROOT="/Users/rey/University/First Semester/Big Data/Project/"
lp=ds.dataset(ROOT+"data/processed/listen_plus",format="parquet").to_table(columns=["uid","item_id","is_organic"]).to_pandas()
print("events",len(lp))
lp["org"]=(lp.is_organic==1).astype(np.int32)
c=lp.groupby("item_id").size().rename("n_all")
order=c.sort_values(ascending=False,kind="stable")
cut=np.searchsorted(np.cumsum(order.to_numpy()),0.2*order.sum())+1
head_ev=set(order.index[:cut]); print("event-head items",cut)
lp["h_ev"]=lp.item_id.isin(head_ev).astype(np.float32)
lp["pop_ev"]=lp.item_id.map(c).astype(np.float64)
g=lp.groupby(["uid","org"]).agg(n=("h_ev","size"),h=("h_ev","sum"),p=("pop_ev","sum")).unstack("org").fillna(0)
n_o,n_r=g[("n",1)],g[("n",0)]
def decomp(name,num_o,num_r,mask=None):
    no,nr=n_o,n_r
    if mask is not None: no,nr,num_o,num_r=no[mask],nr[mask],num_o[mask],num_r[mask]
    pooled_o=num_o.sum()/no.sum(); pooled_r=num_r.sum()/nr.sum()
    both=(no>0)&(nr>0)
    xo=(num_o/no)[both]; xr=(num_r/nr)[both]
    # counterfactual: rec behaviour with organic user weights (users with both)
    wo=no[both]/no[both].sum(); wr=nr[both]/nr[both].sum()
    pr_b=(wr*xr).sum(); po_b=(wo*xo).sum(); cf=(wo*xr).sum()
    print(f"{name}: pooled org {pooled_o:.4f} rec {pooled_r:.4f} gap(rec-org) {pooled_r-pooled_o:+.4f} | users-with-both pooled org {po_b:.4f} rec {pr_b:.4f}"
          f" | within (rec@org weights - org) {cf-po_b:+.4f} | composition (rec - rec@org weights) {pr_b-cf:+.4f} | n_both {both.sum()}")
decomp("all-time head_share(event head)",g[("h",1)],g[("h",0)])
decomp("all-time mean_item_pop(events)",g[("p",1)],g[("p",0)])
m5=(n_o>=5)&(n_r>=5)
decomp("all-time head_share, users >=5/>=5",g[("h",1)],g[("h",0)],m5)
# median paired diff under event head def
d=(g[("h",1)]/n_o-g[("h",0)]/n_r)[m5]
print("event-head within-user median diff org-rec",round(d.median(),4),"mean",round(d.mean(),4),"n",m5.sum())
# correlation organic share vs rec head share
share=n_o/(n_o+n_r)
x=(g[("h",0)]/n_r)[m5]; print("spearman(organic share, rec head share) users>=5/5:",round(share[m5].rank().corr(x.rank()),3),
  " spearman(organic share, org head share):",round(share[m5].rank().corr((g[('h',1)]/n_o)[m5].rank()),3))
