"""Matplotlib figures (RQ1 part)."""
from pathlib import Path

import matplotlib
import matplotlib.ticker
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

COL = {"organic": "#1f77b4", "rec": "#d95f02", "all": "#555555"}


def _save(fig, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_lorenz(pts, path):
    fig, ax = plt.subplots(figsize=(5.5, 5))
    for ev, ls in (("listen_plus", "-"), ("like", "--")):
        for g in ("organic", "rec"):
            d = pts[(pts.event == ev) & (pts.group == g)]
            ax.plot(d.x, d.y, ls, color=COL[g], label=f"{ev} {g}")
    ax.plot([0, 1], [0, 1], ":", color="gray", label="equality")
    ax.set(xlabel="cumulative share of items (ascending popularity)", ylabel="cumulative share of events",
           title="Lorenz curves: organic vs recommendation-driven")
    ax.legend(fontsize=8)
    _save(fig, path)


def plot_longtail(pts, path):
    fig, ax = plt.subplots(figsize=(6, 4.5))
    for g in ("organic", "rec"):
        d = pts[pts.group == g]
        ax.loglog(d["rank"], d["count"], color=COL[g], label=g)
    ax.set(xlabel="item rank", ylabel="Listen+ events", title="Item popularity long tail")
    ax.legend()
    _save(fig, path)


def plot_user_organic_share(u, path):
    fig, (a, b) = plt.subplots(1, 2, figsize=(9, 3.8))
    a.hist(u["share"], bins=40, color=COL["organic"])
    a.set(xlabel="organic share of Listen+ events", ylabel="users", title="Per-user organic share")
    s = np.sort(u["share"].to_numpy())
    b.plot(s, np.arange(1, len(s) + 1) / len(s), color=COL["organic"])
    b.set(xlabel="organic share", ylabel="ECDF", title="ECDF")
    _save(fig, path)


MARK = {"H1": "o", "H2": "s", "H3": "D", "H4": "P", "": "^"}
HPCOL = {"H1": "#1f77b4", "H2": "#d95f02", "H3": "#2ca02c", "H4": "#9467bd", "": "#555555"}


def pareto_front(x, y) -> list[int]:
    """Indices of Pareto-optimal points (lower x, higher y), sorted by x."""
    order = sorted(range(len(x)), key=lambda j: (x[j], -y[j]))
    out, best = [], -np.inf
    for j in order:
        if y[j] > best:
            out.append(j)
            best = y[j]
    return out


def plot_tuning_frontier(t, path):
    fig, ax = plt.subplots(figsize=(6.5, 4.8))
    sc = ax.scatter(t["poplift@10"], t["ndcg@10"], c=np.log10(t["alpha"]), cmap="viridis", s=50, edgecolor="k")
    for _, r in t.iterrows():
        ax.annotate(f"r{int(r['rank'])} reg{r['regParam']:g} a{r['alpha']:g}", (r["poplift@10"], r["ndcg@10"]),
                    fontsize=6, xytext=(3, 3), textcoords="offset points")
    f = pareto_front(t["poplift@10"].tolist(), t["ndcg@10"].tolist())
    ax.plot(t["poplift@10"].iloc[f], t["ndcg@10"].iloc[f], "-", color="k", lw=.8, alpha=.6, zorder=0)
    fig.colorbar(sc, ax=ax, label="log10 alpha")
    ax.set(xlabel="PopLift@10 (val; lower is better)", ylabel="NDCG@10 (val, all)", title="Tuning: accuracy vs popularity bias")
    _save(fig, path)


def plot_perf(df, path):
    """df: stage, wall_s (sum)."""
    d = df.sort_values("wall_s")
    fig, ax = plt.subplots(figsize=(7, 0.32 * len(d) + 1.2))
    ax.barh(d["stage"], d["wall_s"], color="#4c78a8")
    ax.set(xlabel="total wall time (s)", title="Wall time per pipeline stage (all logged runs)")
    for y, v in enumerate(d["wall_s"]):
        ax.text(v, y, f" {v:.0f}", va="center", fontsize=7)
    _save(fig, path)


# ---------------------------------------------------------------- v2 report figures (REVIEW_2 B10)
SHORT = {"full": "Full", "dw_0.5": "dw0.5", "organic": "Organic", "full_sub": "full_sub", "rerank_0.25": "rr.25",
         "rerank_0.5": "rr.5", "rerank_1": "rr1", "rerank_2": "rr2", "rerank_4": "rr4"}
OFFS = [(5, 5), (5, -9), (-30, 5), (-30, -9), (6, 12), (-6, -16)]


def plot_pareto(df, delta, path, targets_title):
    """df: main rows of one target for both modes (eval_mode, hp_set, scenario, poplift@10, ndcg@10), baselines and
    factored_only rows already dropped. delta: delta_vs_full rows (ref == full) for the CI bars."""
    modes = [m for m in ("novel", "repeat") if m in set(df.eval_mode)]
    fig, axes = plt.subplots(1, len(modes), figsize=(6.4 * len(modes), 5.6), squeeze=False)
    for ax, em in zip(axes[0], modes):
        d = df[(df.eval_mode == em)]
        als = d[d.hp_set.fillna("") != ""]
        base = d[d.hp_set.fillna("") == ""]
        dl = delta[(delta.eval_mode == em)] if len(delta) else delta
        for hp, g in als.groupby("hp_set"):
            ax.scatter(g["poplift@10"], g["ndcg@10"], marker=MARK.get(hp, "o"), s=48, color=HPCOL.get(hp, "k"),
                       edgecolor="k", linewidth=.4, label=hp, zorder=3)
            for k, (_, r) in enumerate(g.iterrows()):
                q = dl[(dl.hp_set == hp) & (dl.scenario == r.scenario)] if len(dl) else dl
                if len(q):
                    q = q.iloc[0]
                    ax.errorbar(r["poplift@10"], r["ndcg@10"],
                                xerr=[[float(q.d_poplift10 - q.d_poplift10_lo)], [float(q.d_poplift10_hi - q.d_poplift10)]],
                                fmt="none", ecolor=HPCOL.get(hp, "k"), alpha=.5, lw=1.2, capsize=2, zorder=2)
                ax.annotate(SHORT.get(r.scenario, r.scenario), (r["poplift@10"], r["ndcg@10"]), fontsize=7,
                            xytext=OFFS[k % len(OFFS)], textcoords="offset points", color=HPCOL.get(hp, "k"))
        f = pareto_front(als["poplift@10"].tolist(), als["ndcg@10"].tolist())
        ax.plot(als["poplift@10"].iloc[f], als["ndcg@10"].iloc[f], "-", color="k", lw=.7, alpha=.5, zorder=1)
        xs, ys = als["poplift@10"], als["ndcg@10"]
        px, py = .2 * (xs.max() - xs.min()) + .05, .12 * (ys.max() - ys.min()) + 1e-4
        ax.set_xlim(xs.min() - px, xs.max() + px)
        ax.set_ylim(ys.min() - py, ys.max() + py)
        ax.text(0, -.2, "off-axis baselines (PopLift, NDCG@10): " + "; ".join(
            f"{r.scenario} {r['poplift@10']:.2f}, {r['ndcg@10']:.4f}" for _, r in base.iterrows()),
                transform=ax.transAxes, fontsize=6.5, va="top", wrap=True)
        ax.set(xlabel="PopLift@10 (lower is better)", ylabel="NDCG@10", title=f"{em} / {targets_title}")
        ax.legend(fontsize=8, title="HP set", loc="best")
    fig.suptitle("Accuracy vs popularity bias (horizontal bars: 95% CI of the PopLift change vs Full, same users)", fontsize=9)
    _save(fig, path)


def plot_rq2_components(dec, path):
    """Stacked bars (target all, ndcg-free): cold-start + volume + residual = Organic-Full on all evaluated users."""
    d = dec[(dec.metric == "poplift") & (dec.target == "all")]
    keys = [(hp, em) for hp in sorted(d.hp_set.unique()) for em in ("novel", "repeat") if len(d[(d.hp_set == hp) & (d.eval_mode == em)])]
    comps = [("volume", "volume (full_sub - Full)", "#4c78a8"), ("residual", "residual (Organic - full_sub)", "#f58518"),
             ("cold_start", "cold-start fallback", "#999999")]
    fig, ax = plt.subplots(figsize=(1.6 * len(keys) + 3, 4.6))
    for x, (hp, em) in enumerate(keys):
        g = d[(d.hp_set == hp) & (d.eval_mode == em)].set_index("component")
        pos = neg = 0.0
        for c, lab, col in comps:
            v = g.loc[c, "value"]
            b = pos if v >= 0 else neg
            ax.bar(x, v, bottom=b, color=col, width=.6, label=lab if x == 0 else None, edgecolor="k", linewidth=.4)
            ax.text(x, b + v / 2, f"{v:+.2f}", ha="center", va="center", fontsize=7)
            pos, neg = (pos + v, neg) if v >= 0 else (pos, neg + v)
        t = g.loc["total_all_users"]
        ax.errorbar(x, t.value, yerr=[[t.value - t.ci_lo], [t.ci_hi - t.value]], fmt="D", color="k", ms=5, capsize=3,
                    label="Organic - Full, all users (95% CI)" if x == 0 else None)
    ax.axhline(0, color="k", lw=.6)
    ax.set_xticks(range(len(keys)), [f"{hp}\n{em}" for hp, em in keys])
    ax.set(ylabel="dPopLift@10 vs Full (target all)", title="RQ2: components of the Organic - Full PopLift change")
    ax.set_ylim(top=ax.get_ylim()[1] * 1.3)
    ax.legend(fontsize=7, loc="upper right", ncol=2)
    _save(fig, path)


def plot_alignment(al, path):
    """Dot plot: Organic - full_sub dNDCG@10 by target, panel per eval mode, colour/marker per HP set."""
    modes = [m for m in ("novel", "repeat") if m in set(al.eval_mode)]
    fig, axes = plt.subplots(1, len(modes), figsize=(5.6 * len(modes), 3.6), squeeze=False, sharey=True)
    tg = ["all", "organic", "rec"]
    hps = sorted(al.hp_set.unique())
    for ax, em in zip(axes[0], modes):
        for k, hp in enumerate(hps):
            for y, t in enumerate(tg):
                r = al[(al.eval_mode == em) & (al.hp_set == hp) & (al.target == t)]
                if r.empty:
                    continue
                r = r.iloc[0]
                yy = y + (k - (len(hps) - 1) / 2) * .22
                ax.errorbar(r.d_ndcg10, yy, xerr=[[r.d_ndcg10 - r.d_ndcg10_lo], [r.d_ndcg10_hi - r.d_ndcg10]], fmt=MARK[hp],
                            color=HPCOL[hp], capsize=3, label=hp if y == 0 else None)
                ax.annotate(f"{100 * r.rel_change:+.0f}%", (r.d_ndcg10_hi, yy), xytext=(4, -3), textcoords="offset points",
                            fontsize=7, color=HPCOL[hp])
        ax.axvline(0, color="k", lw=.6, ls=":")
        ax.set_yticks(range(3), tg)
        ax.set(xlabel="NDCG@10: Organic - full_sub (95% CI; label = relative change)", title=em)
        ax.legend(fontsize=8)
    axes[0][0].invert_yaxis()                      # shared y: invert once
    axes[0][0].set_ylabel("target type")
    _save(fig, path)


def plot_rq1_decomp(t, path):
    """Pooled gap (rec - org) split into within-user and composition, per popularity definition."""
    fig, ax = plt.subplots(figsize=(8, 0.9 * len(t) + 1.4))
    y = np.arange(len(t))
    for k, (col, lab, c) in enumerate((("gap_both_users", "total gap", "#555555"), ("composition", "composition (who)", "#d95f02"),
                                       ("within", "within user (what)", "#1f77b4"))):
        v = t[col].to_numpy()
        if col == "gap_both_users":
            err = None
        else:
            err = [v - t[col + "_lo"].to_numpy(), t[col + "_hi"].to_numpy() - v]
        ax.barh(y + (k - 1) * .26, v / t.pooled_org.abs().to_numpy() * 100, height=.24, color=c, label=lab,
                xerr=None if err is None else [e / t.pooled_org.abs().to_numpy() * 100 for e in err], capsize=2)
    ax.axvline(0, color="k", lw=.6)
    ax.set_yticks(y, [f"{r.definition}{' (primary)' if r.role == 'primary' else ''}" for _, r in t.iterrows()], fontsize=7)
    ax.invert_yaxis()
    ax.set(xlabel="rec - organic, % of the organic pooled value", title="RQ1: gap decomposition (users with both event types)")
    ax.legend(fontsize=8)
    _save(fig, path)


def plot_paired(df, path):
    """df: eval_mode, label, scenario, mean_diff, ci_lo, ci_hi (organic - rec NDCG@10). Recency in its own panel."""
    rec = df[df.scenario == "recency"]
    main = df[df.scenario != "recency"]
    modes = [m for m in ("repeat", "novel") if m in set(main.eval_mode)]
    n = max(len(main[main.eval_mode == m]) for m in modes)
    fig, axes = plt.subplots(1, len(modes) + (len(rec) > 0), figsize=(5.2 * (len(modes) + (len(rec) > 0)), 0.3 * n + 2),
                             squeeze=False, gridspec_kw=dict(width_ratios=[1] * len(modes) + [.6] * (len(rec) > 0)))
    panels = [(m, main[main.eval_mode == m]) for m in modes] + ([("recency (own scale)", rec)] if len(rec) else [])
    for ax, (m, d) in zip(axes[0], panels):
        d = d.reset_index(drop=True)
        y = np.arange(len(d))
        lab = d["label"] + ("" if m in modes else " " + d.eval_mode)
        md = d["mean_diff"].to_numpy()
        ax.errorbar(md, y, xerr=[md - d["ci_lo"].to_numpy(), d["ci_hi"].to_numpy() - md], fmt="o", ms=4,
                    color=COL["organic"], ecolor="gray", capsize=2)
        ax.axvline(0, color="k", lw=.6, ls=":")
        ax.set_yticks(y, lab, fontsize=7)
        ax.invert_yaxis()
        ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(5))
        ax.tick_params(axis="x", labelsize=7)
        ax.set_xlabel("NDCG@10: organic - rec target (paired)", fontsize=8)
        ax.set_title(m)
    _save(fig, path)


def plot_lorenz_v2(curves, path):
    """Left: Lorenz over observed items (log-x on the complement). Right: top-share curve with log-x."""
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 4.3))
    for g, nm in (("org", "organic"), ("rec", "rec-driven")):
        d = curves[curves.group == g]
        c = COL["organic" if g == "org" else "rec"]
        a.plot(d.frac_items, d.lorenz, color=c, label=nm)
        b.plot(d.frac_items, d.top_share, color=c, label=nm)
    a.plot([0, 1], [0, 1], ":", color="gray")
    a.set(xlabel="cumulative share of items (ascending, items with >=1 event of the group)", ylabel="cumulative share of events",
          title="Lorenz curve (observed items only)")
    b.set(xscale="log", xlabel="top fraction of items (log scale)", ylabel="cumulative share of events",
          title="Top-heavy view: events captured by the top q items", ylim=(0, 1))
    b.axvline(.1, color="gray", ls=":", lw=.8)
    b.legend()
    a.legend()
    _save(fig, path)


def plot_test_frontier(tf, path):
    """tf: eval_mode, hp_set, scenario, lam, poplift@10, ndcg@10. Full under HP sets + H1 re-rank path."""
    modes = [m for m in ("novel", "repeat") if m in set(tf.eval_mode)]
    fig, axes = plt.subplots(1, len(modes), figsize=(6 * len(modes), 4.6), squeeze=False)
    for ax, em in zip(axes[0], modes):
        d = tf[tf.eval_mode == em]
        f = d[d.scenario == "full"]
        for _, r in f.iterrows():
            ax.scatter(r["poplift@10"], r["ndcg@10"], marker=MARK.get(r.hp_set, "o"), s=60, color=HPCOL.get(r.hp_set, "k"),
                       edgecolor="k", zorder=3)
            ax.annotate(r.hp_set, (r["poplift@10"], r["ndcg@10"]), xytext=(5, 4), textcoords="offset points", fontsize=8)
        rr = d[d.scenario.str.startswith("rerank")].sort_values("lam")
        for hp, g in rr.groupby("hp_set"):
            h1 = f[f.hp_set == hp]
            g = pd.concat([h1.assign(lam=0.0), g]).sort_values("lam") if len(h1) else g
            ax.plot(g["poplift@10"], g["ndcg@10"], "-o", ms=3.5, color=HPCOL.get(hp, "k"), alpha=.7, zorder=2)
            for _, r in g.iterrows():
                if r.lam > 0:
                    ax.annotate(f"{r.lam:g}", (r["poplift@10"], r["ndcg@10"]), xytext=(3, -9), textcoords="offset points",
                                fontsize=6.5)
        ax.set(xlabel="PopLift@10 (test; lower is better)", ylabel="NDCG@10 (test)", title=f"{em} / all: HP sets and re-rank (lambda)")
    _save(fig, path)
