"""T3: RQ1 audit tables (results/tables/rq1_*.csv) and figures."""
import argparse
import json

from fbloop import audit, plots
from fbloop.config import PATHS
from fbloop.perf import check, log_event_summary, step
from fbloop.spark import get_spark

argparse.ArgumentParser().parse_args()
P, T, F_ = PATHS.processed, PATHS.results / "tables", PATHS.figures
T.mkdir(parents=True, exist_ok=True)
spark = get_spark("03_rq1_audit")
lp = spark.read.parquet(str(P / "listen_plus"))
fb = spark.read.parquet(str(P / "feedback"))

with step("rq1_audit", spark) as s:
    conc = audit.concentration_table(lp, fb)
    conc.to_csv(T / "rq1_concentration.csv", index=False)
    audit.overlap_table(lp).to_csv(T / "rq1_overlap.csv", index=False)
    u = audit.user_organic_share(lp)
    summ = audit.organic_share_summary(u)
    summ.to_csv(T / "rq1_user_organic_share.csv", index=False)
    import pandas as pd
    pd.concat([audit.target_diagnostics(P / ph) for ph in ("val", "test")]).to_csv(T / "rq1_targets.csv", index=False)
    plots.plot_lorenz(audit.lorenz_points(lp, fb), F_ / "rq1_lorenz.png")
    plots.plot_longtail(audit.longtail_points(lp), F_ / "rq1_longtail.png")
    plots.plot_user_organic_share(u, F_ / "rq1_user_organic_share.png")
    s["out_path"] = T

# checks
ok = conc.gini.between(0, 1).all() and conc.top1pct_item_share.between(0.01, 1).all()
for ev, d in conc.groupby("event"):
    n = d.set_index("group").n_events
    ok &= n["organic"] + n["rec"] == n["all"]
ok &= u.share.between(0, 1).all()
rep = json.loads((P / "ingest_report.json").read_text())
print("checks pass:", bool(ok))
check("rq1_audit", "gini_top1pct_counts_user_shares", bool(ok), bool(ok))
print(f"rec share of listens {rep['rec_share_of_listens']:.4f} (paper 5B: 0.487); "
      f"of Listen+ {rep['rec_share_of_listen_plus']:.4f}; of likes {rep['rec_share_of_likes']:.4f} (paper: 0.423)")
check("rq1_audit", "rec_share_of_listens_within_0.03_of_paper_0.487", rep["rec_share_of_listens"],
      abs(rep["rec_share_of_listens"] - 0.487) < 0.03)
for f in sorted(T.glob("rq1_*.csv")):
    print(f.name); print(open(f).read())
app_id = spark.sparkContext.applicationId
spark.stop()
log_event_summary(app_id)
