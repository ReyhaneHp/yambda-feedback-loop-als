"""T10: tables, figures and SUMMARY.md from metrics.csv, per_user, runs.jsonl, checks.jsonl, tuning.csv (no Spark)."""
import json
import re

import numpy as np
import pandas as pd

from fbloop import plots
from fbloop import report_tables as rt
from fbloop.config import PATHS
from fbloop.results import METRICS, hp_sets

R, T, FIG, PHASE = PATHS.results, PATHS.results / "tables", PATHS.figures, "test"
T.mkdir(parents=True, exist_ok=True)
FIG.mkdir(parents=True, exist_ok=True)
B, SEED = 1000, 42
TARGETS, MODES = ("all", "organic", "rec"), ("repeat", "novel")
BASE = ["random", "mostpop", "mostpop_org", "recency"]
SCEN_ORDER = ["full", "dw_0.5", "organic", "organic_factored_only", "full_sub", "full_sub_factored_only",
              "rerank_0.25", "rerank_0.5", "rerank_1", "rerank_2", "rerank_4"]
HP = hp_sets()
HPALL = ["H1", "H2", "H3", "H4"]          # H3/H4 (test-frontier fits of Full) appear once 06/07 have run them
BAND = 0.11                               # near-optimal band for the tuning claim (val NDCG within 11% of the best)

# ---------------------------------------------------------------- metrics
m = pd.read_csv(METRICS)
m["eval_mode"] = m["eval_mode"].fillna("repeat") if "eval_mode" in m else "repeat"
for c_ in ("hp_set", "sub_seed"):
    if c_ not in m:
        m[c_] = np.nan
m["seed"] = m["seed"].fillna(42)
m["sub_seed"] = m["sub_seed"].where(m["sub_seed"] != 42)    # sub_seed 42 = the primary full_sub sample
m_all = m.copy()
m = m[(m.phase == PHASE) & m.model.notna()]
m = m[m.model.isin(BASE) | m.hp_set.isin(HPALL)]               # drops the default-HP leftover run
runs = (m.drop_duplicates(["eval_mode", "run_id"])[["eval_mode", "run_id", "hp_set", "scenario", "model", "lam", "seed",
                                                    "sub_seed"]].assign(hp_set=lambda d: d.hp_set.fillna("")))
m = m[(m.seed == 42) & m.sub_seed.isna()]                       # main tables: seed 42, first full_sub sample
clean = m[m.variant == "clean"].copy()
clean["hp_set"], clean["lam"] = clean.hp_set.fillna(""), clean.lam.fillna(-1.0)
clean["col"] = clean.metric + "@" + clean.k.astype(int).astype(str)
wide = (clean.pivot_table(index=["eval_mode", "target", "run_id", "hp_set", "scenario", "model", "lam"],
                          columns="col", values="value", aggfunc="first")
        .join(clean.groupby(["eval_mode", "target", "run_id", "hp_set", "scenario", "model", "lam"], dropna=False)
              .n_users.first()).reset_index())
wide["head_share@10"] = 1 - wide["aplt@10"]
if "coverage_recommendable@100" not in wide:
    wide["coverage_recommendable@100"] = np.nan
wide["coverage_recommendable@100"] = wide["coverage_recommendable@100"].fillna(wide["coverage@100"])
MAIN_COLS = ["ndcg@10", "recall@10", "recall@100", "coverage@100", "coverage_recommendable@100", "arp@10",
             "head_share@10", "poplift@10", "poplift_input@10", "n_users"]


def sort_key(df):
    o = {s: i for i, s in enumerate(BASE + SCEN_ORDER)}
    return df.assign(_o=df.scenario.map(o).fillna(99), _h=df.hp_set.map({"": 0, "H1": 1, "H2": 2, "H3": 3, "H4": 4}).fillna(5)) \
        .sort_values(["_h", "_o"]).drop(columns=["_o", "_h"])


mains = {}
for em in MODES:
    for tg in TARGETS:
        d = sort_key(wide[(wide.eval_mode == em) & (wide.target == tg)])
        d = d[["hp_set", "scenario", "run_id", *MAIN_COLS]]
        d.to_csv(T / f"main_{em}_{tg}.csv", index=False)
        mains[(em, tg)] = d

# ---------------------------------------------------------------- sanity vs paper
off = m[(m.variant == "official") & (m.eval_mode == "repeat") & (m.target == "all")].copy()
off["col"] = off.metric + "@" + off.k.astype(int).astype(str)
off["hp_set"] = off.hp_set.fillna("")
off = off.pivot_table(index=["run_id", "hp_set", "model"], columns="col", values="value").reset_index()
cl = wide[(wide.eval_mode == "repeat") & (wide.target == "all")].set_index("run_id")
off["ndcg@10_clean"] = off.run_id.map(cl["ndcg@10"])
paper = {"als": 0.0407, "mostpop": 0.0186}
off["paper_ndcg@10"] = off.model.map(paper)
off["official_over_paper"] = off["ndcg@10"] / off["paper_ndcg@10"]
off = off.rename(columns={"ndcg@10": "ndcg@10_official", "recall@10": "recall@10_official",
                          "recall@100": "recall@100_official"})
off[["model", "hp_set", "run_id", "ndcg@10_official", "ndcg@10_clean", "recall@10_official", "recall@100_official",
     "paper_ndcg@10", "official_over_paper"]].to_csv(T / "sanity_vs_paper.csv", index=False)

# ---------------------------------------------------------------- tuning frontier
tun = pd.read_csv(T / "tuning.csv")
vm = m_all.copy()
vm = vm[(vm.phase == "val") & (vm.variant == "clean") & (vm.target == "all") & (vm.eval_mode == "repeat")].copy()
vm["col"] = vm.metric + "@" + vm.k.astype(int).astype(str)
vw = vm.pivot_table(index="run_id", columns="col", values="value", aggfunc="first")
vw["head_share@10"] = 1 - vw["aplt@10"]
tf = tun.merge(vw[["ndcg@10", "recall@10", "recall@100", "coverage@100", "arp@10", "head_share@10", "poplift@10",
                   "gini@100"]], left_on="run_id", right_index=True, how="left", suffixes=("", "_m"))
tf.to_csv(T / "tuning_frontier.csv", index=False)

# ---------------------------------------------------------------- per-user data
meta_all = runs
meta = runs[(runs.seed == 42) & runs.sub_seed.isna()]           # primary runs only for the legacy tables
PU, PUT = {}, {}
for _, r in meta_all.iterrows():
    f = R / "per_user" / PHASE / f"{r.run_id}{'__novel' if r.eval_mode == 'novel' else ''}.parquet"
    if f.exists():
        d = pd.read_parquet(f)
        if "arp_profile" in d and set(TARGETS) <= set(d.target):
            PU[(r.eval_mode, r.run_id)] = d
            for tg_ in TARGETS:
                PUT[(r.eval_mode, r.run_id, tg_)] = d[d.target == tg_].set_index("uid")
print("per-user runs:", len(PU))
BOOT = rt.Boot(B, SEED)
boot_idx, ci = BOOT.idx, rt.ci


# paired organic vs rec
rows = []
for (em, rid), d in PU.items():
    if meta[(meta.eval_mode == em) & (meta.run_id == rid)].empty:
        continue
    mt = meta[(meta.eval_mode == em) & (meta.run_id == rid)].iloc[0]
    p = d.pivot(index="uid", columns="target", values="ndcg@10")[["organic", "rec"]].dropna()
    if len(p) < 20:
        continue
    diff = (p["organic"] - p["rec"]).to_numpy()
    lo, hi = ci(diff[boot_idx(len(diff))].mean(1))
    rows.append(dict(eval_mode=em, hp_set=mt.hp_set, scenario=mt.scenario, run_id=rid, n_users=len(p),
                     ndcg10_organic=p["organic"].mean(), ndcg10_rec=p["rec"].mean(), mean_diff=diff.mean(),
                     ci_lo=lo, ci_hi=hi))
paired = sort_key(pd.DataFrame(rows)).sort_values("eval_mode", kind="stable")
paired.to_csv(T / "paired_org_vs_rec.csv", index=False)

# delta vs full
rows = []
for (em, rid), ds in PU.items():
    if meta[(meta.eval_mode == em) & (meta.run_id == rid)].empty:
        continue
    mt = meta[(meta.eval_mode == em) & (meta.run_id == rid)].iloc[0]
    if mt.hp_set == "" or mt.scenario == "full":
        continue
    base_sc = [("full", "full")]
    if mt.scenario.startswith("organic"):
        base_sc.append(("full_sub", "full_sub" + mt.scenario[len("organic"):]))  # organic vs full_sub (same users)
    for ref_name, ref_sc in base_sc:
        ref = meta[(meta.eval_mode == em) & (meta.hp_set == mt.hp_set) & (meta.scenario == ref_sc)]
        if ref_name == "full" and mt.scenario.endswith("factored_only"):
            ref = meta[(meta.eval_mode == em) & (meta.hp_set == mt.hp_set) & (meta.scenario == "full")]
        if ref.empty or (em, ref.iloc[0].run_id) not in PU:
            continue
        dr = PU[(em, ref.iloc[0].run_id)]
        for tg in TARGETS:
            a = ds[ds.target == tg].set_index("uid")
            b = dr[dr.target == tg].set_index("uid")
            j = a.join(b, lsuffix="_s", rsuffix="_r", how="inner")
            if len(j) < 20:
                continue
            n, idx = len(j), boot_idx(len(j))
            prof = j["arp_profile_s"].to_numpy()
            nd_s, nd_r = j["ndcg@10_s"].to_numpy(), j["ndcg@10_r"].to_numpy()
            ar_s, ar_r = j["arp@10_s"].to_numpy(), j["arp@10_r"].to_numpy()
            dn = (nd_s - nd_r)[idx].mean(1)
            pl_s = ar_s[idx].mean(1) / prof[idx].mean(1) - 1
            pl_r = ar_r[idx].mean(1) / prof[idx].mean(1) - 1
            dp = pl_s - pl_r
            pls0, plr0 = ar_s.mean() / prof.mean() - 1, ar_r.mean() / prof.mean() - 1
            rows.append(dict(eval_mode=em, target=tg, hp_set=mt.hp_set, scenario=mt.scenario, ref=ref_name,
                             run_id=rid, n_users=n, ndcg10=nd_s.mean(), ndcg10_ref=nd_r.mean(),
                             d_ndcg10=nd_s.mean() - nd_r.mean(), d_ndcg10_lo=ci(dn)[0], d_ndcg10_hi=ci(dn)[1],
                             poplift10=pls0, poplift10_ref=plr0, d_poplift10=pls0 - plr0,
                             d_poplift10_lo=ci(dp)[0], d_poplift10_hi=ci(dp)[1]))
delta = pd.DataFrame(rows)
if len(delta):
    o = {s: i for i, s in enumerate(SCEN_ORDER)}
    delta = delta.assign(_o=delta.scenario.map(o)).sort_values(["hp_set", "eval_mode", "target", "ref", "_o"]) \
        .drop(columns="_o")
delta.to_csv(T / "delta_vs_full.csv", index=False)

# ---------------------------------------------------------------- RQ1 user-level (test train window)
tp = pd.read_parquet(PATHS.processed / PHASE / "train_pairs", columns=["uid", "item_id", "n_org", "n_rec"])
it = pd.read_parquet(PATHS.processed / PHASE / "items", columns=["item_id", "phi", "is_head"])
tp = tp.merge(it, on="item_id")
tp["is_head"] = tp["is_head"].astype(float)
for g in ("org", "rec"):
    tp[f"{g}_head"], tp[f"{g}_phi"] = tp[f"n_{g}"] * tp.is_head, tp[f"n_{g}"] * tp.phi
u = tp.groupby("uid")[["n_org", "n_rec", "org_head", "rec_head", "org_phi", "rec_phi"]].sum()
pooled = u.sum()
u = u[(u.n_org >= 5) & (u.n_rec >= 5)].copy()
for g in ("org", "rec"):
    u[f"head_share_{g}"], u[f"mean_phi_{g}"] = u[f"{g}_head"] / u[f"n_{g}"], u[f"{g}_phi"] / u[f"n_{g}"]
u.reset_index().to_parquet(T / "rq1_user_level_users.parquet")
rows = []
for name, a, b in (("head_share", "head_share_org", "head_share_rec"), ("mean_phi", "mean_phi_org", "mean_phi_rec")):
    d = (u[a] - u[b]).to_numpy()
    idx = boot_idx(len(d))
    lo, hi = ci(np.median(d[idx], axis=1))
    mlo, mhi = ci(d[idx].mean(1))
    pk = name.split("_")[0] if name == "head_share" else "phi"
    rows.append(dict(metric=name, n_users=len(d), median_organic=u[a].median(), median_rec=u[b].median(),
                     median_diff_org_minus_rec=np.median(d), median_diff_lo=lo, median_diff_hi=hi,
                     mean_diff_org_minus_rec=d.mean(), mean_diff_lo=mlo, mean_diff_hi=mhi,
                     share_users_org_gt_rec=(d > 0).mean(),
                     pooled_organic=(pooled.org_head / pooled.n_org if name == "head_share" else pooled.org_phi / pooled.n_org),
                     pooled_rec=(pooled.rec_head / pooled.n_rec if name == "head_share" else pooled.rec_phi / pooled.n_rec)))
rq1u = pd.DataFrame(rows)
rq1u.to_csv(T / "rq1_user_level.csv", index=False)

# ---------------------------------------------------------------- RQ2 tables on factored users (REVIEW_2 B6/B7)
users = pd.read_parquet(PATHS.processed / PHASE / "users").set_index("uid")
hps_present = [h for h in HPALL if h in set(runs.hp_set)]
dec = rt.rq2_decomposition(PUT, runs, users, BOOT, hps_present)
dec.to_csv(T / "rq2_decomposition.csv", index=False)
inp = rt.input_profiles(PATHS.processed / PHASE, users)
plin = rt.rq2_plinput(PUT, runs, users, inp, BOOT, hps_present)
plin.to_csv(T / "rq2_plinput.csv", index=False)
qrt = rt.rq2_by_organic_share(PUT, runs, users, inp, BOOT, hps_present)
qrt.to_csv(T / "rq2_by_organic_share.csv", index=False)
align = rt.rq2_target_alignment(dec)
align.to_csv(T / "rq2_target_alignment.csv", index=False)
seedt = rt.seed_robustness(PUT, runs, users, hps_present)
if seedt is not None:
    seedt.to_csv(T / "seed_robustness.csv", index=False)
else:
    (T / "seed_robustness.csv").unlink(missing_ok=True)
    print("seed_robustness: only one replicate available, skipped")

# ---------------------------------------------------------------- RQ1 decomposition (REVIEW_2 B8)
tw = rt.train_window_user(PATHS.processed / PHASE)
at_user, at_item = rt.alltime_user_item(PATHS.processed / "listen_plus", T / "rq1_alltime_user.parquet",
                                        T / "rq1_alltime_item.parquet")
at_user = at_user.set_index("uid")
mk = lambda d, no, nr, ho, hr: d[[no, nr, ho, hr]].set_axis(["no", "nr", "ho", "hr"], axis=1)
rq1d = rt.rq1_decomposition([
    ("train-window pair-count head, event-weighted", "primary", mk(tw, "ev_o", "ev_r", "evh_o", "evh_r"), 5),
    ("train-window pair-count head, pair-weighted", "robustness", mk(tw, "pr_o", "pr_r", "prh_o", "prh_r"), 5),
    ("train-window mean phi, event-weighted", "robustness", mk(tw, "ev_o", "ev_r", "evphi_o", "evphi_r"), 5),
    ("all-time event-count head (audit), event-weighted", "robustness", mk(at_user, "n_o", "n_r", "h_o", "h_r"), 5),
    ("all-time mean item popularity, event-weighted", "robustness", mk(at_user, "n_o", "n_r", "p_o", "p_r"), 5),
], BOOT)
rq1d.to_csv(T / "rq1_decomposition.csv", index=False)
lorenz = rt.lorenz_curves(at_item)

# ---------------------------------------------------------------- test frontier (HP sets and re-rank on test)
fr = wide[(wide.target == "all") & (((wide.scenario == "full") & wide.hp_set.isin(HPALL)) |
                                    ((wide.scenario.str.startswith("rerank")) & (wide.hp_set == "H1")))].copy()
fr["lam"] = np.where(fr.scenario == "full", 0.0, fr.lam)
fr = fr[["eval_mode", "hp_set", "scenario", "lam", "run_id", "ndcg@10", "poplift@10", "arp@10", "head_share@10",
         "coverage@100", "n_users"]].sort_values(["eval_mode", "scenario", "hp_set", "lam"])
frontier_new = bool(set(fr.hp_set) & {"H3", "H4"}) or bool(set(fr.scenario) & {"rerank_2", "rerank_4"})
if frontier_new:
    fr.to_csv(T / "test_frontier.csv", index=False)
else:
    for f_ in (T / "test_frontier.csv", FIG / "test_frontier.png"):
        f_.unlink(missing_ok=True)
    print("test_frontier: no H3/H4 or rerank_2/rerank_4 rows yet, skipped")

# ---------------------------------------------------------------- perf.csv
recs_ = [json.loads(l) for l in (R / "runs.jsonl").read_text().splitlines() if l.strip()]
steps = pd.DataFrame([r for r in recs_ if "kind" not in r]).drop(columns=["params", "extra"], errors="ignore")
ev = pd.DataFrame([r for r in recs_ if r.get("kind") == "event_log"]).drop(columns=["kind"], errors="ignore")
perf = steps.merge(ev[["app_id", "step", "n_tasks", "executor_run_s", "shuffle_read_bytes", "shuffle_write_bytes",
                       "memory_spill_bytes", "disk_spill_bytes"]], on=["app_id", "step"], how="left")
# stage = step name without the model / run-id suffix (B9: '.' must be matched, e.g. reg0.1, w0.5, lam0.25)
perf["stage"] = (perf.step.str.replace(r"_(als|random|mostpop|recency)[\w.]*$", "", regex=True)
                 .str.replace(r"_(val|test)(_[\w.]*)?$", "", regex=True)
                 .str.replace(r"_(H\d)(__novel)?$", "", regex=True))
perf[["script", "stage", "step", "app_id", "run_ts", "wall_s", "rows_in", "rows_out", "out_bytes", "n_tasks",
      "shuffle_read_bytes", "shuffle_write_bytes", "memory_spill_bytes", "disk_spill_bytes"]] \
    .to_csv(T / "perf.csv", index=False)

# ---------------------------------------------------------------- figures
for f_ in FIG.glob("pareto_*_*.png"):                  # replaced by pareto_{target}.png (novel | repeat side by side)
    f_.unlink()
for tg in TARGETS:
    d = pd.concat([mains[(em, tg)].assign(eval_mode=em) for em in MODES])
    d = d[~d.scenario.str.endswith("factored_only")]
    dl = delta[(delta.target == tg) & (delta.ref == "full") & ~delta.scenario.str.endswith("factored_only")]
    plots.plot_pareto(d, dl, FIG / f"pareto_{tg}.png", f"target {tg}")
plots.plot_tuning_frontier(tf, FIG / "tuning_frontier.png")
pp = paired.assign(label=paired.hp_set + " " + paired.scenario)
plots.plot_paired(pp, FIG / "paired_org_vs_rec.png")
plots.plot_perf(perf.groupby("stage", as_index=False).wall_s.sum(), FIG / "perf_stages.png")
plots.plot_rq2_components(dec, FIG / "rq2_components.png")
plots.plot_alignment(align, FIG / "rq2_target_alignment.png")
plots.plot_rq1_decomp(rq1d, FIG / "rq1_decomposition.png")
plots.plot_lorenz_v2(lorenz, FIG / "rq1_lorenz.png")
if frontier_new:
    plots.plot_test_frontier(fr, FIG / "test_frontier.png")

# ---------------------------------------------------------------- checks (ingest/split checks added once)
ck = R / "checks.jsonl"
lines = [json.loads(l) for l in ck.read_text().splitlines() if l.strip()] if ck.exists() else []
if not any(c["script"] == "02_build_splits.py" for c in lines):
    rep = json.loads((PATHS.processed / "ingest_report.json").read_text())
    with ck.open("a") as f:
        for ph in ("val", "test"):
            for k, v in rep[f"phase_{ph}"].items():
                if k.startswith("check_"):
                    f.write(json.dumps({"script": "02_build_splits.py", "step": f"{ph}_split",
                                        "check": k[len("check_"):], "value": v, "pass": bool(v)}) + "\n")
    lines = [json.loads(l) for l in ck.read_text().splitlines() if l.strip()]
chk = pd.DataFrame(lines).drop_duplicates(["script", "step", "check"], keep="last")
chk.to_csv(T / "checks_summary.csv", index=False)


# ---------------------------------------------------------------- SUMMARY.md (claims follow REVIEW_2 (b); numbers from tables)
conc = pd.read_csv(T / "rq1_concentration.csv").set_index(["event", "group"])
ovl = pd.read_csv(T / "rq1_overlap.csv").iloc[0]
tgs = pd.read_csv(T / "rq1_targets.csv")
tgt_raw = pd.read_parquet(PATHS.processed / PHASE / "targets")


def mrow(em, tg, hp, sc):
    d = mains[(em, tg)]
    d = d[(d.scenario == sc) & (d.hp_set.fillna("") == hp)]
    return d.iloc[0]


def drow(hp, em, tg, sc, ref="full"):
    d = delta[(delta.hp_set == hp) & (delta.eval_mode == em) & (delta.target == tg) & (delta.scenario == sc)
              & (delta.ref == ref)]
    return d.iloc[0]


def ci_s(v, lo, hi, nd=4):
    return f"{v:+.{nd}f} [{lo:+.{nd}f}, {hi:+.{nd}f}]"


def verdict(lo, hi):
    return "CI excludes 0" if lo > 0 or hi < 0 else "CI includes 0"


def prow(hp, em, sc):
    return paired[(paired.hp_set.fillna("") == hp) & (paired.eval_mode == em) & (paired.scenario == sc)].iloc[0]


def DC(hp, em, tg, met, comp):
    return dec[(dec.hp_set == hp) & (dec.eval_mode == em) & (dec.target == tg) & (dec.metric == met)
               & (dec.component == comp)].iloc[0]


def dcs(hp, em, tg, met, comp, nd=2):
    r = DC(hp, em, tg, met, comp)
    return ci_s(r.value, r.ci_lo, r.ci_hi, nd)


def pct(x):
    return f"{100 * x:.0f}%"


L = []
a = L.append
hp_txt = "; ".join(f"{k}: rank {v['rank']}, reg {v['regParam']:g}, alpha {v['alpha']:g}" for k, v in HP.items())
n_all = int(mrow("repeat", "all", "H1", "full").n_users)
n_nov = int(mrow("novel", "all", "H1", "full").n_users)
n_fac = int(DC("H1", "novel", "all", "poplift", "total").n_factored)
n_fb = int(DC("H1", "novel", "all", "poplift", "total").n_users) - n_fac
a("# Summary (test phase; every number is in results/tables/*.csv)")
a("")
a(f"Setup: Yambda-50M Listen+ replica, test day, {n_all} evaluated users (repeat/all), {n_nov} with a novel target "
  f"(novel/all). Hyper-parameter sets: {hp_txt} (maxIter 10). Main tables use ALS seed 42 and the first full_sub sample. CIs are paired user "
  f"bootstraps ({B} resamples, seed {SEED}) and cover user sampling only. PopLift = group ARP@10 / profile ARP - 1. "
  f"RQ2 contrasts are computed on factored users (users with organic history, n={n_fac} in novel/all); the {n_fb} evaluated "
  f"users without organic history get a MostPop-org fallback list and are reported as a separate cold-start component.")
a("")
a("## Accuracy on this benchmark: mostly replay (main_*.csv, rq1_targets.csv)")
o = off[off.model == "als"].iloc[0]
rc, fu_r, fu_n = mrow("repeat", "all", "", "recency"), mrow("repeat", "all", "H1", "full"), mrow("novel", "all", "H1", "full")
mp_n = mrow("novel", "all", "", "mostpop")
t_all = tgt_raw[~tgt_raw.in_train]
rec_share = (~t_all.is_org).mean()
a(f"- Official-variant NDCG@10 of Full H1 is {o['ndcg@10_official']:.4f} vs the paper's 0.0407 ({o['official_over_paper']:.2f}x); "
  f"MostPop {off[off.model == 'mostpop'].iloc[0]['ndcg@10_official']:.4f} vs 0.0186 (sanity_vs_paper.csv).")
a(f"- Under the official protocol, a non-learned 'replay the last 100 tracks' list scores NDCG@10 {rc['ndcg@10']:.3f} vs "
  f"{fu_r['ndcg@10']:.3f} for tuned ALS ({rc['ndcg@10'] / fu_r['ndcg@10']:.1f}x), because "
  f"{pct(tgs[(tgs.phase == 'test') & (tgs.target == 'all')].share_in_train.iloc[0])} of next-day target pairs are repeats. "
  f"We therefore report discovery accuracy separately (unseen items only). There, ALS reaches NDCG@10 {fu_n['ndcg@10']:.4f} against "
  f"{mp_n['ndcg@10']:.4f} for MostPop.")
a(f"- {pct(rec_share)} of novel (discovery) target pairs are rec-driven ({int((~t_all.is_org).sum())} of {len(t_all)}), so novel/all accuracy "
  f"largely measures predicting what the production recommender will surface.")
a("")
a("## RQ1: is rec-driven consumption different from organic? (rq1_concentration.csv, rq1_decomposition.csv)")
lo_, rc_ = conc.loc[("listen_plus", "organic")], conc.loc[("listen_plus", "rec")]
a(f"- Pooled over all events, rec-driven Listen+ looks {'less' if rc_.head_share < lo_.head_share else 'more'} head-heavy than organic "
  f"(all-time head share {rc_.head_share:.3f} vs {lo_.head_share:.3f}; mean item popularity {rc_.mean_item_pop:.0f} vs {lo_.mean_item_pop:.0f}; "
  f"Gini {rc_.gini:.3f} vs {lo_.gini:.3f}). Item-level agreement is weak: top-1000 Jaccard {ovl.jaccard_top1000:.2f}, Spearman "
  f"{ovl.spearman_org_rec:.2f} on the union catalog, {ovl.spearman_both_gt0:.2f} on items with both counts > 0.")
pri = rq1d[rq1d.role == "primary"].iloc[0]
aud = rq1d[rq1d.definition.str.startswith("all-time event-count")].iloc[0]
a(f"- Decomposition of the pooled gap (rec - organic, users with both event types): under the audit's all-time event-count head the gap is "
  f"{aud.gap_both_users:+.3f}, of which composition (who consumes via recommendations) is {ci_s(aud.composition, aud.composition_lo, aud.composition_hi, 3)} "
  f"and within-user (what the same user listens to) {ci_s(aud.within, aud.within_lo, aud.within_hi, 3)}: {pct(aud.composition_share_of_gap)} of the gap is compositional.")
a(f"- Under the train-window pair-count head used by our models (primary definition), pooled head share is {pri.pooled_org:.3f} organic vs "
  f"{pri.pooled_rec:.3f} rec (gap {ci_s(pri.gap_pooled, pri.gap_pooled_lo, pri.gap_pooled_hi, 3)}, so the pooled gap is not a reversal); "
  f"composition {ci_s(pri.composition, pri.composition_lo, pri.composition_hi, 3)}, within-user {ci_s(pri.within, pri.within_lo, pri.within_hi, 3)}. "
  f"The composition term is negative under {int((rq1d.composition < 0).sum())} of {len(rq1d)} definitions tested (rec events come disproportionately "
  f"from users with niche taste).")
dirn = ("more mainstream than" if pri.median_diff_hi < 0 else "less mainstream than" if pri.median_diff_lo > 0 else "as popular as")
a(f"- Within users (>=5 organic and >=5 rec events, n={int(pri.n_users_min)}), median paired head-share difference (organic - rec) is "
  f"{ci_s(pri.median_diff_org_minus_rec, pri.median_diff_lo, pri.median_diff_hi, 3)}: rec-driven listens are {dirn} the same user's organic listens "
  f"under the pair-count definition; under the audit's event-count head the difference is {ci_s(aud.median_diff_org_minus_rec, aud.median_diff_lo, aud.median_diff_hi, 3)}. "
  f"The sign depends on the popularity definition (rq1_decomposition.csv); it is not driven by recommendations steering a given user to the tail.")
a("")
a("## RQ2: does removing rec-driven training data change popularity bias? (rq2_*.csv; factored users)")
a("Removing recommendation-driven interactions does not reduce ALS popularity bias; it increases it.")
for hp in hps_present:
    if hp not in ("H1", "H2"):
        continue
    for em in ("novel", "repeat"):
        tot, vol, res = (DC(hp, em, "all", "poplift", c) for c in ("total", "volume", "residual"))
        cs, ta = DC(hp, em, "all", "poplift", "cold_start"), DC(hp, em, "all", "poplift", "total_all_users")
        a(f"- {hp} {em}/all (n={int(tot.n_factored)} factored users): Organic-only ALS lists have dPopLift@10 {dcs(hp, em, 'all', 'poplift', 'total')} vs Full "
          f"(Full level {DC(hp, em, 'all', 'poplift', 'full_level').value:.2f}). Of this, volume (full_sub - Full, a random sample of the same per-user size) is "
          f"{dcs(hp, em, 'all', 'poplift', 'volume')} = {pct(vol.value / tot.value)}, and the residual at equal volume (Organic - full_sub) is "
          f"{dcs(hp, em, 'all', 'poplift', 'residual')} = {pct(res.value / tot.value)}. The {n_fb if em == 'novel' else int(tot.n_users - tot.n_factored)} "
          f"users with no organic history add a separate cold-start component {dcs(hp, em, 'all', 'poplift', 'cold_start')}; "
          f"all-user Organic - Full (main tables) is {dcs(hp, em, 'all', 'poplift', 'total_all_users')}.")
pl = plin[plin.target == "all"].set_index(["hp_set", "eval_mode"])
for hp in ("H1", "H2"):
    if hp not in hps_present:
        continue
    for em in ("novel", "repeat"):
        r = pl.loc[(hp, em)]
        a(f"- Relative to each model's own input (PL_input, rq2_plinput.csv; {hp} {em}): Organic {r.poplift_input_organic:.2f} vs full_sub "
          f"{r.poplift_input_full_sub:.2f} (diff {ci_s(r.d_poplift_input_org_minus_sub, r.d_poplift_input_lo, r.d_poplift_input_hi, 2)}, "
          f"{verdict(r.d_poplift_input_lo, r.d_poplift_input_hi)}); input ARP {r.input_arp_organic:.4f} (organic) vs {r.input_arp_full_sub:.4f} (full_sub sample) vs "
          f"{r.input_arp_full:.4f} (full profile), so the Organic input itself is {100 * (r.input_arp_organic / r.input_arp_full_sub - 1):.0f}% more popular than the volume-matched sample.")
qq = qrt[(qrt.hp_set == "H1") & (qrt.target == "all") & (qrt.eval_mode == "novel")].set_index("quartile")
a(f"- The residual is heterogeneous (rq2_by_organic_share.csv, H1 novel/all, quartiles of organic share Q1 = rec-heavy ... Q4 = organic-heavy): dPopLift "
  + ", ".join(f"{q} {qq.loc[q].d_poplift10:+.2f}" for q in qq.index) + "; input phi difference (organic - full_sub sample) "
  + ", ".join(f"{q} {qq.loc[q].d_input_phi:+.4f}" for q in qq.index)
  + f"; Spearman(dARP, d input phi) = {qq.spearman_darp_dinput_all_quartiles.iloc[0]:.2f}. For rec-heavy users the few organic listens are more "
  "mainstream, so training only on them gives more popular lists.")
al_ = align.set_index(["hp_set", "eval_mode", "target"])
for hp in ("H1", "H2"):
    if hp not in hps_present:
        continue
    for em in ("novel", "repeat"):
        parts = []
        for tg in ("organic", "rec", "all"):
            r = al_.loc[(hp, em, tg)]
            parts.append(f"{tg} {ci_s(r.d_ndcg10, r.d_ndcg10_lo, r.d_ndcg10_hi)} ({100 * r.rel_change:+.0f}%)")
        a(f"- Target alignment at equal volume (Organic - full_sub dNDCG@10, rq2_target_alignment.csv; {hp} {em}): " + "; ".join(parts) + ".")
a("- Organic-only training changes what is predicted, not just how popular it is: it improves accuracy on organically found items and lowers it on "
  "recommendation-driven items, and the two effects roughly cancel on the all-target metric. Models trained on rec-driven logs are rewarded offline for "
  "predicting the production recommender's footprint.")
dw = drow("H1", "novel", "all", "dw_0.5")
dw2 = drow("H2", "novel", "all", "dw_0.5") if "H2" in hps_present else None
a(f"- Supporting evidence without a volume change: down-weighting rec pairs (dw_0.5, same pairs) gives dPopLift {ci_s(dw.d_poplift10, dw.d_poplift10_lo, dw.d_poplift10_hi, 2)} "
  f"at H1" + (f" and {dw2.d_poplift10:+.2f} at H2" if dw2 is not None else "") + " (novel/all); caveat: it also lowers the confidence of rec pairs.")
if seedt is not None:
    st = seedt.set_index(["hp_set", "eval_mode", "target", "metric", "component"])
    reps = [c for c in seedt.columns if c.startswith("v_")]
    for key, lab, nd in ((("H1", "novel", "all", "poplift", "residual"), "residual dPopLift (novel/all)", 3),
                         (("H1", "novel", "all", "poplift", "volume"), "volume dPopLift (novel/all)", 3),
                         (("H1", "novel", "organic", "ndcg", "residual"), "Organic - full_sub dNDCG@10 on organic targets (novel)", 4),
                         (("H1", "novel", "rec", "ndcg", "residual"), "Organic - full_sub dNDCG@10 on rec targets (novel)", 4)):
        if key not in st.index:
            continue
        r = st.loc[key]
        a(f"- Seed robustness (seed_robustness.csv, H1): {lab} = " + ", ".join(f"{c[2:]} {r[c]:+.{nd}f}" for c in reps if pd.notna(r[c]))
          + f"; mean over {int(r.n_seeds)} ALS seeds {r.mean_seeds:+.{nd}f}, SD {r.sd_seeds:.{nd}f}.")
else:
    a("- Seed robustness (extra ALS seeds, second full_sub sample): not available yet (seed_robustness.csv is written once those runs exist).")
a("")
a("## RQ3: popularity re-ranking of Full's top-500 (delta_vs_full.csv)")
lams = [x for x in ("0.25", "0.5", "1", "2", "4") if f"rerank_{x}" in set(delta.scenario)]
for hp in hps_present:
    if hp not in ("H1", "H2"):
        continue
    for em in ("novel", "repeat"):
        parts = []
        for lam in lams:
            r_ = delta[(delta.hp_set == hp) & (delta.eval_mode == em) & (delta.target == "all") & (delta.scenario == f"rerank_{lam}") & (delta.ref == "full")]
            if len(r_):
                r_ = r_.iloc[0]
                parts.append(f"lam {lam}: dPopLift {r_.d_poplift10:+.2f}, dNDCG {ci_s(r_.d_ndcg10, r_.d_ndcg10_lo, r_.d_ndcg10_hi)}")
        a(f"- {hp} {em}/all vs Full: " + "; ".join(parts) + ".")
f_, r1 = mrow("novel", "all", "H1", "full"), mrow("novel", "all", "H1", "rerank_1")
r1d = drow("H1", "novel", "all", "rerank_1")
a(f"- A popularity-penalised re-rank (lam 1, H1 novel/all) cuts top-10 ARP@10 from {f_['arp@10']:.3f} to {r1['arp@10']:.3f} ({100 * (r1['arp@10'] / f_['arp@10'] - 1):+.0f}%), "
  f"PopLift {f_['poplift@10']:.2f} to {r1['poplift@10']:.2f}, head share of the top-10 {f_['head_share@10']:.2f} to {r1['head_share@10']:.2f}, and raises "
  f"coverage@100 {f_['coverage@100']:.3f} to {r1['coverage@100']:.3f} ({100 * (r1['coverage@100'] / f_['coverage@100'] - 1):+.0f}%), with dNDCG@10 {ci_s(r1d.d_ndcg10, r1d.d_ndcg10_lo, r1d.d_ndcg10_hi)} "
  f"({verdict(r1d.d_ndcg10_lo, r1d.d_ndcg10_hi)}). It is the only intervention tested that lowers PopLift; data-side interventions raise it. "
  f"Caveats: candidates are Full's top-500 and PopLift stays > 0.")
a("")
a("## Hyper-parameters: accuracy vs bias (tuning_frontier.csv, pareto_*.png, test_frontier.csv)")
b1 = tf.sort_values("ndcg10_all", ascending=False).iloc[0]
band = tf[tf.ndcg10_all >= (1 - BAND) * b1.ndcg10_all]
a(f"- Val (repeat/all): best-NDCG fit (rank {int(b1['rank'])}, reg {b1.regParam:g}, alpha {b1.alpha:g}) has NDCG@10 {b1.ndcg10_all:.4f}, PopLift@10 {b1.poplift10:.2f}. "
  f"Tuning by NDCG@10 selects a low-confidence model; among the {len(band)} settings within {pct(BAND)} of the best val NDCG@10, PopLift@10 ranges from "
  f"{band.poplift10.min():.2f} to {band.poplift10.max():.2f}. At rank 64, reg 0.1, alpha 1/10/40 gives PopLift "
  + "/".join(f"{tf[(tf['rank'] == 64) & (tf.regParam == 0.1) & (tf.alpha == al)].poplift10.iloc[0]:.2f}" for al in (1, 10, 40))
  + " at NDCG@10 " + "/".join(f"{tf[(tf['rank'] == 64) & (tf.regParam == 0.1) & (tf.alpha == al)].ndcg10_all.iloc[0]:.4f}" for al in (1, 10, 40)) + ".")
for em in ("novel", "repeat"):
    h1, h2 = mrow(em, "all", "H1", "full"), mrow(em, "all", "H2", "full")
    a(f"- Test {em}/all Full: H1 NDCG@10 {h1['ndcg@10']:.4f}, PopLift {h1['poplift@10']:.2f}, coverage@100 {h1['coverage@100']:.3f}; "
      f"H2 {h2['ndcg@10']:.4f}, {h2['poplift@10']:.2f}, {h2['coverage@100']:.3f}; H1 - H2 PopLift {h1['poplift@10'] - h2['poplift@10']:+.2f} "
      f"(vs Organic - Full on factored users {DC('H1', em, 'all', 'poplift', 'total').value:+.2f}).")
if frontier_new:
    for em in ("novel", "repeat"):
        d_ = fr[fr.eval_mode == em]
        fl = d_[d_.scenario == "full"].sort_values("hp_set")
        rrs = d_[d_.scenario.str.startswith("rerank")].sort_values("lam")
        a(f"- Test frontier {em}/all (test_frontier.csv): Full " + "; ".join(f"{r.hp_set} NDCG {r['ndcg@10']:.4f} / PopLift {r['poplift@10']:.2f}" for _, r in fl.iterrows())
          + "; H1 re-rank " + "; ".join(f"lam {r.lam:g} {r['ndcg@10']:.4f} / {r['poplift@10']:.2f}" for _, r in rrs.iterrows()) + ".")
else:
    a("- Test-set frontier with the alpha = 40 / rank-128 fits and lam 2, 4 re-rank: not available yet (test_frontier.csv is written once those runs exist).")
a("")
a("## Organic vs rec targets (paired_org_vs_rec.csv)")
for em in ("repeat", "novel"):
    r1, r2 = prow("H1", em, "full"), prow("", em, "mostpop")
    a(f"- {em}, {int(r1.n_users)} users with both: Full H1 NDCG@10 organic {r1.ndcg10_organic:.4f} vs rec {r1.ndcg10_rec:.4f}, "
      f"diff {ci_s(r1.mean_diff, r1.ci_lo, r1.ci_hi)} ({verdict(r1.ci_lo, r1.ci_hi)}); MostPop diff {ci_s(r2.mean_diff, r2.ci_lo, r2.ci_hi)}.")
r3 = prow("H1", "repeat", "organic")
a(f"- The Organic model favours organic targets: repeat diff {ci_s(r3.mean_diff, r3.ci_lo, r3.ci_hi)}.")
a("")
a("## Caveats")
a("- One test day; no impression logs, so 'rec-driven' means consumption on any algorithmic surface, not exposure.")
a("- CIs cover user sampling only (not ALS seed or full_sub sample variance; see seed_robustness.csv when present). The volume effect means less data in general: "
  "fewer pairs and fewer items with factors (full_sub is at least as catalog-restricted as Organic).")
a("- The RQ1 within-user sign depends on the popularity definition (rq1_decomposition.csv). Gini@10 is saturated; read head_share@10 and PopLift.")
npass, nfail = int(chk["pass"].sum()), int((~chk["pass"]).sum())
a(f"- Checks (checks_summary.csv): {npass} pass, {nfail} flagged ({', '.join(sorted(set(chk[~chk['pass']].check)))}).")
(R / "SUMMARY.md").write_text("\n".join(L) + "\n")
print("\n".join(L))
