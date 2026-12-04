"""Evaluate one recommendation run and persist metric rows + per-user metrics (sections 6, 10; CHANGES_v2 §2-3)."""
from datetime import datetime, timezone

from pyspark.sql import DataFrame, Window, functions as F

from . import metrics
from .config import PATHS, SEED
from .perf import check, step
from .results import replace_metrics

PER_USER_COLS = ["ndcg@10", "recall@10", "recall@100", "arp@10", "aplt@10", "arp_profile"]
TARGETS = ("all", "organic", "rec")


def mode_suffix(eval_mode: str) -> str:
    return "__novel" if eval_mode == "novel" else ""


def metric_rows(agg: dict, **base) -> list[dict]:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rows = []
    for name, v in agg.items():
        if name == "n_users":
            continue
        m, k = name.split("@")
        rows.append(dict(base, metric=m, k=int(k), value=float(v), n_users=agg["n_users"], created_at=now))
    return rows


def check_recs(step_name: str, recs: DataFrame, k: int, n_users: int, *, train_pairs: DataFrame | None = None,
               monotone: bool = True) -> None:
    """Acceptance checks on a recs table: k unique items for every user, scores non-increasing, no seen items (novel)."""
    g = recs.groupBy("uid").agg(F.count("*").alias("n"), F.countDistinct("item_id").alias("nd"))
    n_u = g.count()
    bad = g.filter((F.col("n") != k) | (F.col("nd") != k)).count()
    check(step_name, f"users_with_recs_eq_{n_users}", n_u, n_u == n_users)
    check(step_name, f"users_not_{k}_unique_items", bad, bad == 0)
    if monotone:
        w = Window.partitionBy("uid").orderBy("rank")
        dec = recs.withColumn("prev", F.lag("score").over(w)).filter(F.col("score") > F.col("prev") + 1e-6).count()
        check(step_name, "score_increase_violations", dec, dec == 0)
    if train_pairs is not None:
        nseen = recs.join(train_pairs.select("uid", "item_id"), ["uid", "item_id"], "left_semi").count()
        check(step_name, "novel_recs_in_train_profile", nseen, nseen == 0)


def evaluate_run(spark, recs: DataFrame, targets: DataFrame, items: DataFrame, users: DataFrame, *,
                 phase: str, run_id: str, scenario: str, model: str, profile_col: str = "arp_profile",
                 official: bool = False, hyper: dict | None = None, w=None, lam=None,
                 eval_mode: str = "repeat", hp_set: str | None = None, n_recommendable: int | None = None,
                 seed: int = SEED, sub_seed: int | None = None) -> dict:
    """Clean metrics for targets all/organic/rec (+ official/all if `official`); returns {(target,variant): agg}.

    Metric rows replace earlier rows of the same (phase, run_id, eval_mode); per-user metrics (all three targets)
    go to results/per_user/{phase}/{run_id}[__novel].parquet.
    """
    hyper = hyper or {}
    novel = eval_mode == "novel"
    base = dict(phase=phase, eval_mode=eval_mode, run_id=run_id, hp_set=hp_set, scenario=scenario, model=model,
                w=w, lam=lam, rank=hyper.get("rank"), reg=hyper.get("regParam"), alpha=hyper.get("alpha"),
                max_iter=hyper.get("maxIter"), seed=seed, sub_seed=sub_seed)
    combos = [(t, "clean") for t in TARGETS] + ([("all", "official")] if official and not novel else [])
    rows, per_user, aggs = [], [], {}
    with step(f"metrics_{run_id}{mode_suffix(eval_mode)}", spark, phase=phase, run_id=run_id, eval_mode=eval_mode) as st:
        recs = recs.cache()
        for target, variant in combos:
            agg, pu = metrics.evaluate(recs, targets, items, users, target=target, variant=variant,
                                       profile_col=profile_col, novel=novel, n_recommendable=n_recommendable)
            aggs[(target, variant)] = agg
            rows += metric_rows(agg, target=target, variant=variant, **base)
            if variant == "clean":
                per_user.append(pu.select("uid", "target", *PER_USER_COLS))
        out = PATHS.results / "per_user" / phase / f"{run_id}{mode_suffix(eval_mode)}.parquet"
        out.parent.mkdir(parents=True, exist_ok=True)
        pu_all = per_user[0]
        for p in per_user[1:]:
            pu_all = pu_all.unionByName(p)
        pu_all.write.mode("overwrite").parquet(str(out))
        recs.unpersist()
        st["out_path"] = out
    replace_metrics(rows)
    return aggs
