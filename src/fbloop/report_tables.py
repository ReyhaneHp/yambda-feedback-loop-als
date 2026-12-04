"""Pandas-only report tables (REVIEW_2 c1/c4): RQ2 decomposition, PL_input, quartiles, alignment, RQ1 decomposition, seeds.

`PUT` = {(eval_mode, run_id, target): per-user DataFrame indexed by uid}; `runs` = one row per (eval_mode, run_id)
with hp_set, scenario, seed (NaN -> 42) and sub_seed (NaN = primary sample).
"""
import numpy as np
import pandas as pd
import pyarrow.dataset as ds

TARGETS, MODES = ("all", "organic", "rec"), ("repeat", "novel")


def ci(v):
    return np.percentile(v, [2.5, 97.5])


class Boot:
    def __init__(self, B=1000, seed=42):
        self.B, self.seed, self._c = B, seed, {}

    def idx(self, n):
        if n not in self._c:
            self._c[n] = np.random.default_rng(self.seed).integers(0, n, size=(self.B, n))
        return self._c[n]


def _g(num, den, m, I):
    """sum(num*m)/sum(den*m); with bootstrap index matrix I -> one value per resample."""
    a, b = num * m, den * m
    return a.sum() / b.sum() if I is None else a[I].sum(1) / b[I].sum(1)


def find_run(runs, em, hp, sc, seed=42, sub=None):
    d = runs[(runs.eval_mode == em) & (runs.hp_set == hp) & (runs.scenario == sc) & (runs.seed == seed)]
    d = d[d.sub_seed.isna()] if sub is None else d[d.sub_seed == sub]
    return d.run_id.iloc[0] if len(d) else None


def frame(PUT, em, rids: dict, target, cols=("ndcg@10", "arp@10")):
    """Inner join of per-user columns of several runs: columns f'{col}_{name}' plus 'prof' (full profile ARP)."""
    parts = []
    for name, rid in rids.items():
        d = PUT.get((em, rid, target))
        if d is None:
            return None
        parts.append(d[list(cols)].add_suffix(f"_{name}"))
    j = pd.concat(parts, axis=1, join="inner")
    first = PUT[(em, next(iter(rids.values())), target)]
    j["prof"] = first["arp_profile"].reindex(j.index)
    return j.dropna(subset=["prof"])


# ------------------------------------------------------------------ RQ2 decomposition
def decomp_stats(j, fac, I):
    """Organic (O), full_sub (S), Full (F) contrasts. fac: 0/1 factored-user mask aligned with j."""
    one, f = np.ones(len(j)), fac.astype(float)
    prof = j["prof"].to_numpy()
    out = {}
    for met, col in (("poplift", "arp@10"), ("ndcg", "ndcg@10")):
        den = prof if met == "poplift" else one
        sh = -1.0 if met == "poplift" else 0.0
        v = lambda n, m: _g(j[f"{col}_{n}"].to_numpy(), den, m, I) + sh
        F_f, O_f, S_f, F_a, O_a = v("F", f), v("O", f), v("S", f), v("F", one), v("O", one)
        out.update({(met, "full_level"): F_f, (met, "organic_level"): O_f, (met, "full_sub_level"): S_f,
                    (met, "total"): O_f - F_f, (met, "volume"): S_f - F_f, (met, "residual"): O_f - S_f,
                    (met, "total_all_users"): O_a - F_a, (met, "cold_start"): (O_a - F_a) - (O_f - F_f)})
        if met == "ndcg":
            out[(met, "residual_rel")] = O_f / S_f - 1
    return out


def rq2_decomposition(PUT, runs, users, boot, hps, mode_targets=None):
    rows = []
    fac_all = (users.n_profile_org > 0)
    for hp in hps:
        for em in MODES:
            ids = {n: find_run(runs, em, hp, sc) for n, sc in (("F", "full"), ("O", "organic"), ("S", "full_sub"))}
            if None in ids.values():
                continue
            for tg in TARGETS:
                j = frame(PUT, em, ids, tg)
                if j is None or len(j) < 20:
                    continue
                fac = fac_all.reindex(j.index).fillna(False).to_numpy()
                I = boot.idx(len(j))
                pt, bs = decomp_stats(j, fac, None), decomp_stats(j, fac, I)
                for (met, comp), v in pt.items():
                    lo, hi = ci(bs[(met, comp)])
                    rows.append(dict(hp_set=hp, eval_mode=em, target=tg, metric=met, component=comp, value=v, ci_lo=lo,
                                     ci_hi=hi, n_users=len(j), n_factored=int(fac.sum())))
    return pd.DataFrame(rows)


def rq2_target_alignment(dec):
    d = dec[(dec.metric == "ndcg") & dec.component.isin(["residual", "residual_rel", "organic_level", "full_sub_level"])]
    p = d.pivot_table(index=["hp_set", "eval_mode", "target", "n_factored"], columns="component",
                      values=["value", "ci_lo", "ci_hi"], aggfunc="first")
    o = pd.DataFrame({"ndcg10_organic": p[("value", "organic_level")], "ndcg10_full_sub": p[("value", "full_sub_level")],
                      "d_ndcg10": p[("value", "residual")], "d_ndcg10_lo": p[("ci_lo", "residual")],
                      "d_ndcg10_hi": p[("ci_hi", "residual")], "rel_change": p[("value", "residual_rel")],
                      "rel_lo": p[("ci_lo", "residual_rel")], "rel_hi": p[("ci_hi", "residual_rel")]})
    return o.reset_index()


def seed_robustness(PUT, runs, users, hps):
    """One row per contrast; one column per replicate (seed / sub_seed sample), mean and SD over ALS seeds."""
    fac_all = users.n_profile_org > 0
    rows = {}
    reps = []
    for hp in hps:
        s = runs[(runs.hp_set == hp) & (runs.scenario == "full_sub")][["seed", "sub_seed"]].drop_duplicates()
        for _, r in s.iterrows():
            sub = None if pd.isna(r.sub_seed) else r.sub_seed
            lab = f"seed{int(r.seed)}" + ("" if sub is None else f"_sub{int(sub)}")
            for em in MODES:
                ids = {"F": find_run(runs, em, hp, "full", r.seed), "O": find_run(runs, em, hp, "organic", r.seed),
                       "S": find_run(runs, em, hp, "full_sub", r.seed, sub)}
                if None in ids.values():
                    continue
                for tg in TARGETS:
                    j = frame(PUT, em, ids, tg)
                    if j is None or len(j) < 20:
                        continue
                    fac = fac_all.reindex(j.index).fillna(False).to_numpy()
                    for (met, comp), v in decomp_stats(j, fac, None).items():
                        rows.setdefault((hp, em, tg, met, comp), {})[lab] = v
            reps.append((lab, sub is None))
    if len({lab for lab, _ in reps}) < 2:
        return None
    t = pd.DataFrame(rows).T
    t.index.names = ["hp_set", "eval_mode", "target", "metric", "component"]
    seeds = [lab for lab, prim in dict(reps).items() if prim and lab in t]
    t["n_seeds"] = t[seeds].notna().sum(1)
    t["mean_seeds"], t["sd_seeds"] = t[seeds].mean(1), t[seeds].std(1, ddof=1)
    t["mean_all_replicates"] = t[[c for c in t if c.startswith("seed")]].mean(1)
    return t.reset_index().rename(columns={c: f"v_{c}" for c in t if c.startswith("seed")})


# ------------------------------------------------------------------ PL_input (B7) and organic-share quartiles
def input_profiles(proc, users):
    """Mean phi of each model's actual input per user: organic (arp_profile_org), full_sub sample, full (arp_profile)."""
    it = pd.read_parquet(proc / "items", columns=["item_id", "phi"]).set_index("item_id").phi
    fs = ds.dataset(proc / "full_sub_pairs", format="parquet")
    cols = ["uid", "item_id"] + (["sub_seed"] if "sub_seed" in fs.schema.names else [])
    fs = fs.to_table(columns=cols).to_pandas()
    if "sub_seed" in fs:
        fs = fs[fs.sub_seed.isna() | (fs.sub_seed == 42)]
    sub_in = fs.assign(phi=fs.item_id.map(it)).groupby("uid").phi.mean()
    return pd.DataFrame({"in_O": users.arp_profile_org, "in_S": sub_in.reindex(users.index),
                         "in_F": users.arp_profile})


def rq2_plinput(PUT, runs, users, inp, boot, hps):
    rows = []
    for hp in hps:
        for em in MODES:
            ids = {n: find_run(runs, em, hp, sc) for n, sc in (("F", "full"), ("O", "organic"), ("S", "full_sub"))}
            if None in ids.values():
                continue
            for tg in TARGETS:
                j = frame(PUT, em, ids, tg)
                if j is None:
                    continue
                j = j[(users.n_profile_org > 0).reindex(j.index).fillna(False).to_numpy()]
                j = j.join(inp).dropna(subset=["in_O", "in_S", "in_F"])
                if len(j) < 20:
                    continue
                n, I = len(j), boot.idx(len(j))
                one = np.ones(n)

                def st(I):
                    a = {k: _g(j[f"arp@10_{k}"].to_numpy(), j[f"in_{k}"].to_numpy(), one, I) - 1 for k in "OSF"}
                    return a, {k: _g(j[f"arp@10_{k}"].to_numpy(), j["prof"].to_numpy(), one, I) - 1 for k in "OSF"}
                (a0, p0), (a1, p1) = st(None), st(I)
                r = dict(hp_set=hp, eval_mode=em, target=tg, n_factored_users=n,
                         input_arp_organic=j.in_O.mean(), input_arp_full_sub=j.in_S.mean(), input_arp_full=j.in_F.mean())
                for k, nm in (("O", "organic"), ("S", "full_sub"), ("F", "full")):
                    lo, hi = ci(a1[k])
                    r.update({f"poplift_input_{nm}": a0[k], f"poplift_input_{nm}_lo": lo, f"poplift_input_{nm}_hi": hi,
                              f"poplift_fullprofile_{nm}": p0[k]})
                lo, hi = ci(a1["O"] - a1["S"])
                r.update(d_poplift_input_org_minus_sub=a0["O"] - a0["S"], d_poplift_input_lo=lo, d_poplift_input_hi=hi,
                         d_poplift_fullprofile_org_minus_sub=p0["O"] - p0["S"])
                rows.append(r)
    return pd.DataFrame(rows)


def rq2_by_organic_share(PUT, runs, users, inp, boot, hps):
    rows = []
    share = users.n_profile_org / users.n_profile
    for hp in hps:
        for em in MODES:
            ids = {n: find_run(runs, em, hp, sc) for n, sc in (("O", "organic"), ("S", "full_sub"))}
            if None in ids.values():
                continue
            for tg in TARGETS:
                j = frame(PUT, em, ids, tg)
                if j is None:
                    continue
                j = j[(users.n_profile_org > 0).reindex(j.index).fillna(False).to_numpy()]
                j = j.join(inp[["in_O", "in_S"]]).dropna(subset=["in_O", "in_S"])
                if len(j) < 40:
                    continue
                j["share"] = share.reindex(j.index)
                j["q"] = pd.qcut(j.share, 4, labels=["Q1", "Q2", "Q3", "Q4"])
                j["d_arp"], j["d_in"] = j["arp@10_O"] - j["arp@10_S"], j.in_O - j.in_S
                rho = j.d_arp.rank().corr(j.d_in.rank())
                for q, g in j.groupby("q", observed=True):
                    I = boot.idx(len(g))
                    pr = g["prof"].to_numpy()
                    dp = lambda I_: (_g(g["arp@10_O"].to_numpy(), pr, np.ones(len(g)), I_)
                                     - _g(g["arp@10_S"].to_numpy(), pr, np.ones(len(g)), I_))
                    lo, hi = ci(dp(I))
                    rows.append(dict(hp_set=hp, eval_mode=em, target=tg, quartile=q, n_users=len(g),
                                     share_lo=g.share.min(), share_hi=g.share.max(), d_poplift10=dp(None),
                                     d_poplift10_lo=lo, d_poplift10_hi=hi, d_arp10=g.d_arp.mean(),
                                     d_input_phi=g.d_in.mean(), d_ndcg10=(g["ndcg@10_O"] - g["ndcg@10_S"]).mean(),
                                     spearman_darp_dinput_all_quartiles=rho))
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ RQ1 decomposition (B8)
def alltime_user_item(listen_plus_dir, path_user, path_item):
    """All-time per-user and per-item organic/rec counts (event-count head = top 20% event mass, as in audit.py)."""
    if path_user.exists() and path_item.exists():
        return pd.read_parquet(path_user), pd.read_parquet(path_item)
    t = ds.dataset(listen_plus_dir, format="parquet").to_table(columns=["uid", "item_id", "is_organic"])
    uid, it, org = (t[c].to_numpy() for c in ("uid", "item_id", "is_organic"))
    org = org == 1
    del t
    items, inv = np.unique(it, return_inverse=True)
    n_i = len(items)
    c_o, c_r = np.bincount(inv[org], minlength=n_i), np.bincount(inv[~org], minlength=n_i)
    cnt = c_o + c_r
    order = np.argsort(-cnt, kind="stable")
    cut = np.searchsorted(np.cumsum(cnt[order]), 0.2 * cnt.sum()) + 1
    head = np.zeros(n_i)
    head[order[:cut]] = 1.0
    h, p = head[inv], cnt[inv].astype(np.float64)
    del it
    us, uinv = np.unique(uid, return_inverse=True)
    nu = len(us)
    bc = lambda m, w=None: np.bincount(uinv[m], weights=None if w is None else w[m], minlength=nu)
    user = pd.DataFrame({"uid": us, "n_o": bc(org), "n_r": bc(~org), "h_o": bc(org, h), "h_r": bc(~org, h),
                         "p_o": bc(org, p), "p_r": bc(~org, p)})
    item = pd.DataFrame({"item_id": items, "n_org": c_o, "n_rec": c_r})
    user.to_parquet(path_user)
    item.to_parquet(path_item)
    return user, item


def train_window_user(proc):
    tp = pd.read_parquet(proc / "train_pairs", columns=["uid", "item_id", "n_org", "n_rec"])
    it = pd.read_parquet(proc / "items", columns=["item_id", "phi", "is_head"])
    tp = tp.merge(it, on="item_id")
    tp["is_head"] = tp.is_head.astype(float)
    po, pr = (tp.n_org > 0).astype(int), (tp.n_rec > 0).astype(int)
    d = pd.DataFrame({"uid": tp.uid, "ev_o": tp.n_org, "ev_r": tp.n_rec, "pr_o": po, "pr_r": pr,
                      "evh_o": tp.n_org * tp.is_head, "evh_r": tp.n_rec * tp.is_head,
                      "evphi_o": tp.n_org * tp.phi, "evphi_r": tp.n_rec * tp.phi,
                      "prh_o": po * tp.is_head, "prh_r": pr * tp.is_head})
    return d.groupby("uid").sum()


def _rq1_stats(no, nr, ho, hr, both, m5, I):
    """pooled org/rec, within/composition on users with both, median diff on users with >=5/>=5."""
    xr = np.divide(hr, nr, out=np.zeros_like(hr, dtype=float), where=nr > 0)
    b = both.astype(float)
    S = (lambda x: x.sum()) if I is None else (lambda x: x[I].sum(1))
    po, pr = S(ho) / S(no), S(hr) / S(nr)
    po_b, pr_b = S(ho * b) / S(no * b), S(hr * b) / S(nr * b)
    cf = S(no * b * xr) / S(no * b)
    xo = np.divide(ho, no, out=np.zeros_like(ho, dtype=float), where=no > 0)
    d = np.where(m5, xo - xr, np.nan)
    med = np.nanmedian(d) if I is None else np.nanmedian(d[I], axis=1)
    return dict(pooled_org=po, pooled_rec=pr, gap_pooled=pr - po, within=cf - po_b, composition=pr_b - cf, median=med)


def rq1_decomposition(defs, boot):
    """defs: list of (label, role, DataFrame[no, nr, ho, hr], min_count). Gap = rec - org."""
    rows = []
    for label, role, d, mn in defs:
        no, nr, ho, hr = (d[c].to_numpy(float) for c in ("no", "nr", "ho", "hr"))
        both, m5 = (no > 0) & (nr > 0), (no >= mn) & (nr >= mn)
        I = boot.idx(len(d))
        p, b = _rq1_stats(no, nr, ho, hr, both, m5, None), _rq1_stats(no, nr, ho, hr, both, m5, I)
        r = dict(definition=label, role=role, n_users=len(d), n_users_both=int(both.sum()), n_users_min=int(m5.sum()))
        for k in ("pooled_org", "pooled_rec", "gap_pooled", "within", "composition", "median"):
            r[k] = p[k]
            if k in ("gap_pooled", "within", "composition", "median"):
                r[k + "_lo"], r[k + "_hi"] = ci(b[k])
        r["gap_both_users"] = p["within"] + p["composition"]
        r["composition_share_of_gap"] = p["composition"] / r["gap_both_users"]
        rows.append(r)
    return pd.DataFrame(rows).rename(columns={"median": "median_diff_org_minus_rec", "median_lo": "median_diff_lo",
                                              "median_hi": "median_diff_hi"})


def lorenz_curves(item):
    """Lorenz (ascending) and top-share curves per group over items with >=1 event of that group."""
    out = []
    for g in ("org", "rec"):
        c = np.sort(item[f"n_{g}"].to_numpy(float)[item[f"n_{g}"].to_numpy() > 0])
        n = len(c)
        x = np.arange(1, n + 1) / n
        y = np.cumsum(c) / c.sum()
        top = np.cumsum(c[::-1]) / c.sum()
        sel = np.unique(np.round(np.geomspace(1, n, 600)).astype(int)) - 1
        out.append(pd.DataFrame({"group": g, "frac_items": x[sel], "lorenz": y[sel], "top_share": top[sel]}))
    return pd.concat(out)
