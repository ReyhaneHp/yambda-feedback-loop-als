import numpy as np, pandas as pd
ROOT="/Users/rey/University/First Semester/Big Data/Project/"
P=ROOT+"data/processed/test/"; PU=ROOT+"results/per_user/test/"
fs=pd.read_parquet(P+"full_sub_pairs",columns=["uid","item_id"])
it=pd.read_parquet(P+"items",columns=["item_id","phi"]).set_index("item_id").phi
users=pd.read_parquet(P+"users").set_index("uid")
sub_in=fs.assign(phi=lambda d:d.item_id.map(it)).groupby("uid").phi.mean()
for hp in ["als_r128_reg0.1_a1_it10_w","als_r64_reg1_a10_it10_w"]:
  for mode in ["__novel",""]:
    a=pd.read_parquet(PU+hp+"0"+mode+".parquet"); b=pd.read_parquet(PU+hp+"1_sub"+mode+".parquet"); f=pd.read_parquet(PU+hp+"1"+mode+".parquet")
    a,b,f=[x[x.target=="all"].set_index("uid")["arp@10"] for x in (a,b,f)]
    U=a.index[a.index.isin(users[users.n_profile_org>0].index)]
    po=users.arp_profile_org.reindex(U).mean(); ps=sub_in.reindex(U).mean(); pf=users.arp_profile.reindex(U).mean()
    print(hp[:20],mode or "repeat","n",len(U),f"input ARP: organic {po:.4f} full_sub(actual sample) {ps:.4f} full profile {pf:.4f} | "
          f"PL_input organic {a[U].mean()/po-1:.3f} full_sub {b[U].mean()/ps-1:.3f} full {f[U].mean()/pf-1:.3f}")
