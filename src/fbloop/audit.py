"""RQ1 data-audit statistics (section 8). Item-level aggregates are collected to pandas (<= 934k items)."""
from pathlib import Path

import numpy as np
import pandas as pd
from pyspark.sql import DataFrame, functions as F

from .config import HEAD_MASS


def gini(x: np.ndarray) -> float:
    """Gini of non-negative counts (zeros included)."""
    x = np.sort(np.asarray(x, dtype="float64"))
    n, tot = len(x), x.sum()
    return float(((2 * np.arange(1, n + 1) - n - 1) * x).sum() / (n * tot)) if tot > 0 else 0.0


def _spearman(a: pd.Series, b: pd.Series) -> float:
    """Spearman correlation as Pearson on average ranks (no scipy)."""
    return float(a.rank().corr(b.rank()))


def _item_counts(df: DataFrame) -> pd.DataFrame:
    """Per item: n_org, n_rec, n_all over the union catalog of this event table."""
    c = (df.groupBy("item_id").agg(F.sum("is_organic").cast("long").alias("n_org"), F.count("*").alias("n_all"))
         .toPandas())
    c["n_rec"] = c["n_all"] - c["n_org"]
    return c.sort_values("item_id").reset_index(drop=True)


def _event_tables(lp: DataFrame, fb: DataFrame) -> dict[str, pd.DataFrame]:
    return {"listen_plus": _item_counts(lp), "like": _item_counts(fb.filter(F.col("event_type") == "like"))}


def _groups(c: pd.DataFrame) -> dict[str, np.ndarray]:
    return {"organic": c["n_org"].to_numpy(), "rec": c["n_rec"].to_numpy(), "all": c["n_all"].to_numpy()}


def concentration_table(lp: DataFrame, fb: DataFrame) -> pd.DataFrame:
    """{listen_plus, like} x {organic, rec, all}; head defined on all-event counts of the event type."""
    rows = []
    for ev, c in _event_tables(lp, fb).items():
        allc = c["n_all"].to_numpy()
        order = np.argsort(-allc, kind="stable")
        head = np.zeros(len(c), bool)
        head[order[: int(np.searchsorted(np.cumsum(allc[order]), HEAD_MASS * allc.sum()) + 1)]] = True
        for g, x in _groups(c).items():
            n, tot = len(x), x.sum()
            top = np.sort(x)[::-1][: int(np.ceil(0.01 * n))].sum()
            rows.append(dict(event=ev, group=g, n_events=int(tot), n_items_with_ge1=int((x > 0).sum()),
                             n_union_items=n, share_of_events=tot / allc.sum(), gini=gini(x),
                             top1pct_item_share=top / tot, head_share=x[head].sum() / tot,
                             mean_item_pop=float((x * allc).sum() / tot)))
    return pd.DataFrame(rows)


def lorenz_points(lp: DataFrame, fb: DataFrame, n_points: int = 1000) -> pd.DataFrame:
    """Lorenz curve (cum. item share vs cum. event share) per event x group over the union catalog."""
    out = []
    for ev, c in _event_tables(lp, fb).items():
        for g, x in _groups(c).items():
            x = np.sort(x)
            cum = np.concatenate([[0], np.cumsum(x)]) / x.sum()
            idx = np.unique(np.linspace(0, len(x), n_points).astype(int))
            out.append(pd.DataFrame(dict(event=ev, group=g, x=idx / len(x), y=cum[idx])))
    return pd.concat(out, ignore_index=True)


def longtail_points(lp: DataFrame, n_points: int = 1000) -> pd.DataFrame:
    """Item rank vs Listen+ count (organic / rec), log-spaced ranks."""
    c = _item_counts(lp)
    out = []
    for g in ("organic", "rec"):
        x = np.sort(c["n_org" if g == "organic" else "n_rec"].to_numpy())[::-1]
        x = x[x > 0]
        r = np.unique(np.geomspace(1, len(x), n_points).astype(int))
        out.append(pd.DataFrame(dict(group=g, rank=r, count=x[r - 1])))
    return pd.concat(out, ignore_index=True)


def overlap_table(lp: DataFrame) -> pd.DataFrame:
    """Jaccard of top-1000 organic vs rec items; Spearman of organic vs rec counts over union items."""
    c = _item_counts(lp)
    top = lambda col: set(c.sort_values([col, "item_id"], ascending=[False, True]).item_id.head(1000))
    a, b = top("n_org"), top("n_rec")
    both, ge10 = c[(c.n_org > 0) & (c.n_rec > 0)], c[c.n_all >= 10]
    t10k = c.sort_values(["n_all", "item_id"], ascending=[False, True]).head(10_000)
    return pd.DataFrame([dict(jaccard_top1000=len(a & b) / len(a | b),
                              spearman_org_rec=_spearman(c["n_org"], c["n_rec"]),
                              spearman_both_gt0=_spearman(both["n_org"], both["n_rec"]),
                              spearman_nall_ge10=_spearman(ge10["n_org"], ge10["n_rec"]),
                              spearman_top10k=_spearman(t10k["n_org"], t10k["n_rec"]),
                              n_union_items=len(c), n_both_gt0=len(both), n_nall_ge10=len(ge10))])


def user_organic_share(lp: DataFrame) -> pd.DataFrame:
    """Per user: n_listen_plus, n_org, organic share."""
    u = (lp.groupBy("uid").agg(F.count("*").alias("n_lp"), F.sum("is_organic").cast("long").alias("n_org"))
         .toPandas())
    u["share"] = u["n_org"] / u["n_lp"]
    return u


def organic_share_summary(u: pd.DataFrame) -> pd.DataFrame:
    q = u["share"].quantile([0, .1, .25, .5, .75, .9, 1]).to_numpy()
    cols = ["min", "p10", "p25", "median", "p75", "p90", "max"]
    return pd.DataFrame([dict(zip(cols, q), n_users=len(u), n_users_zero_organic=int((u["n_org"] == 0).sum()),
                              spearman_share_vs_activity=_spearman(u["share"], u["n_lp"]))])


def target_diagnostics(phase_dir: Path) -> pd.DataFrame:
    """T_all / T_org summary for one phase directory (targets + items parquet)."""
    t = pd.read_parquet(Path(phase_dir) / "targets")
    cat = set(pd.read_parquet(Path(phase_dir) / "items", columns=["item_id"]).item_id)
    t["in_catalog"] = t["item_id"].isin(cat)
    rows = []
    for name, d in (("all", t), ("organic", t[t["is_org"]])):
        rows.append(dict(phase=Path(phase_dir).name, target=name, n_users=d["uid"].nunique(),
                         n_target_pairs=len(d), share_organic=d["is_org"].mean(), share_in_train=d["in_train"].mean(),
                         share_not_in_catalog=1 - d["in_catalog"].mean()))
    return pd.DataFrame(rows)
