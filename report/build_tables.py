"""Generate every result table and plot data file of the report from results/tables/*.csv.

Usage (from the repo root or from report/):  python report/build_tables.py
Only the Python standard library is needed. Output goes to report/generated/.
"""
import csv
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "results" / "tables"
OUT = Path(__file__).resolve().parent / "generated"
OUT.mkdir(exist_ok=True)


def read(name):
    with open(SRC / f"{name}.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def one(rows, **kw):
    hit = [r for r in rows if all(r[k] == v for k, v in kw.items())]
    assert len(hit) == 1, (kw, len(hit))
    return hit[0]


def fa(x, d=2, sign=False):
    """Fixed-point number, typeset with Persian digits by the \\fa macro."""
    s = f"{float(x):{'+' if sign else ''},.{d}f}"
    if float(s.replace(",", "")) == 0:
        s = s.lstrip("+-")
    return rf"\fa{{{s}}}"


def pct(x, d=0, sign=False):
    s = f"{100 * float(x):{'+' if sign else ''}.{d}f}"
    return rf"\pct{{{s.lstrip('+-') if float(s) == 0 else s}}}"


def ci(lo, hi, d=2, sign=True):
    f = f"{{:{'+' if sign else ''}.{d}f}}"
    return rf"\ci{{{f.format(float(lo))}}}{{{f.format(float(hi))}}}"


def table(name, spec, head, rows):
    """rows: list of cell lists, or the string 'mid' for a rule."""
    body = [r"\begin{tabular}{" + spec + "}", r"\toprule",
            " & ".join(rf"\thead{{{h}}}" for h in head) + r" \\", r"\midrule"]
    body += [r"\midrule" if r == "mid" else " & ".join(r) + r" \\" for r in rows]
    body += [r"\bottomrule", r"\end{tabular}", ""]
    (OUT / f"{name}.tex").write_text("\n".join(body), encoding="utf-8", newline="\n")


def dat(name, head, rows):
    lines = [" ".join(head)] + [" ".join(str(c) for c in r) for r in rows]
    (OUT / f"{name}.dat").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


b = lambda s: rf"\textbf{{{s}}}"
stack = lambda v, c: rf"\begin{{tabular}}[t]{{@{{}}c@{{}}}}{v}\\[-2pt]{{\scriptsize\color{{muted}}{c}}}\end{{tabular}}"

# ---------------------------------------------------------------- RQ1
conc = read("rq1_concentration")
rows = []
for ev, lab in (("listen_plus", r"\lr{Listen+}"), ("like", "لایک")):
    for g, gl in (("organic", "ارگانیک"), ("rec", "پیشنهادمحور")):
        r = one(conc, event=ev, group=g)
        rows.append([lab, gl, fa(r["n_events"], 0), pct(r["share_of_events"], 1), fa(r["n_items_with_ge1"], 0),
                     fa(r["gini"], 3), fa(r["top1pct_item_share"], 3), fa(r["head_share"], 3), fa(r["mean_item_pop"], 0)])
    if ev == "listen_plus":
        rows.append("mid")
table("rq1_concentration", "llccccccc",
      ["رویداد", "منشأ", "تعداد", "سهم", "آهنگ یکتا", "جینی", r"سهم \pct{1} بالا", "سهم سر", "میانگین محبوبیت"], rows)

dec = read("rq1_decomposition")
DEF = [("all-time event-count head (audit), event-weighted", "کل دوره، سرِ مبتنی بر تعداد پخش"),
       ("train-window pair-count head, event-weighted", "بازه‌ی آموزش، سرِ مبتنی بر تعداد شنونده"),
       ("train-window pair-count head, pair-weighted", "همان تعریف، با وزن یکسان برای هر زوج")]
rows, pts = [], []
for i, (d, lab) in enumerate(DEF):
    r = one(dec, definition=d)
    rows.append([lab, fa(r["pooled_org"], 3), fa(r["pooled_rec"], 3)] + [
        stack(fa(r[k], 3, True), ci(r[f"{c}_lo"], r[f"{c}_hi"], 3))
        for k, c in (("gap_pooled", "gap_pooled"), ("composition", "composition"), ("within", "within"))])
    pts.append([i] + [float(r[k]) * s for k, s in (("composition", 100), ("within", 100))]
               + [100 * (float(r["composition_hi"]) - float(r["composition"])), 100 * (float(r["composition"]) - float(r["composition_lo"])),
                  100 * (float(r["within_hi"]) - float(r["within"])), 100 * (float(r["within"]) - float(r["within_lo"]))])
table("rq1_decomposition", "p{5.2cm}ccccc",
      ["تعریف محبوبیت", "ارگانیک", "پیشنهادمحور", "اختلاف", "اثر ترکیب کاربران", "اثر درون‌کاربر"], rows)
dat("rq1_decomposition", ["x", "comp", "within", "cp", "cm", "wp", "wm"], pts)

# ---------------------------------------------------------------- sanity, baselines
san = read("sanity_vs_paper")
rows = []
for m, lab in (("als", r"\lr{ALS (Full, H1)}"), ("mostpop", r"\lr{MostPop}")):
    r = one(san, model=m)
    rows.append([lab, fa(r["ndcg@10_official"], 4), fa(r["paper_ndcg@10"], 4), pct(r["official_over_paper"], 1)])
table("sanity", "lccc", ["مدل", "این پروژه", "مقاله", "نسبت"], rows)

NA, RA = read("main_novel_all"), read("main_repeat_all")
rows = []
for sc, lab in (("random", "Random"), ("mostpop", "MostPop"), ("mostpop_org", "MostPop-org"), ("recency", "Recency"), ("full", "ALS Full")):
    kw = dict(scenario=sc, hp_set="H1" if sc == "full" else "")
    r = one(RA, **kw)
    n = one(NA, **kw) if sc != "recency" else None
    rows.append([rf"\lr{{{lab}}}", fa(r["ndcg@10"], 4), fa(r["recall@10"], 4), fa(r["poplift@10"], 2),
                 *([fa(n["ndcg@10"], 4), fa(n["recall@10"], 4), fa(n["poplift@10"], 2)] if n else ["—"] * 3)])
(OUT / "baselines.tex").write_text("\n".join(
    [r"\begin{tabular}{lcccccc}", r"\toprule",
     r"& \multicolumn{3}{c}{\thead{حالت تکرار}} & \multicolumn{3}{c}{\thead{حالت کشف}} \\",
     r"\cmidrule(lr){2-4}\cmidrule(lr){5-7}",
     r"\thead{مدل} & \lr{NDCG@10} & \lr{Recall@10} & \lr{PopLift} & \lr{NDCG@10} & \lr{Recall@10} & \lr{PopLift} \\", r"\midrule"]
    + [" & ".join(r) + r" \\" for r in rows] + [r"\bottomrule", r"\end{tabular}", ""]), encoding="utf-8", newline="\n")

# ---------------------------------------------------------------- scenarios
SC = [("full", "Full"), ("dw_0.5", "dw\\_0.5"), ("organic", "Organic"), ("full_sub", "full\\_sub")]


def scen_rows(src):
    rows = []
    for hp in ("H1", "H2"):
        for sc, lab in SC:
            r = one(src, hp_set=hp, scenario=sc)
            rows.append([rf"\lr{{{hp}}}", rf"\lr{{{lab}}}", fa(r["ndcg@10"], 4), fa(r["recall@100"], 4), fa(r["coverage@100"], 3),
                         fa(r["arp@10"], 3), fa(r["head_share@10"], 2), fa(r["poplift@10"], 2)])
        if hp == "H1":
            rows.append("mid")
    return rows


HEAD = ["پیکربندی", "سناریو", r"\lr{NDCG@10}", r"\lr{Recall@100}", r"\lr{Coverage@100}", r"\lr{ARP@10}", "سهم سر", r"\lr{PopLift}"]
table("scenarios_novel", "llcccccc", HEAD, scen_rows(NA))
table("scenarios_repeat", "llcccccc", HEAD, scen_rows(RA))

rd = read("rq2_decomposition")
COMP = [("total", r"اثر کل (\lr{Organic} منهای \lr{Full})"), ("volume", r"\quad اثر حجم (\lr{full\_sub} منهای \lr{Full})"),
        ("residual", r"\quad اثر نوع داده (\lr{Organic} منهای \lr{full\_sub})")]
rows = []
for c, lab in COMP:
    cells = [lab]
    for hp in ("H1", "H2"):
        for mode in ("novel", "repeat"):
            r = one(rd, hp_set=hp, eval_mode=mode, target="all", metric="poplift", component=c)
            cells.append(stack(b(fa(r["value"], 2, True)) if c == "total" else fa(r["value"], 2, True), ci(r["ci_lo"], r["ci_hi"])))
    rows.append(cells)
(OUT / "rq2_decomposition.tex").write_text("\n".join(
    [r"\begin{tabular}{lcccc}", r"\toprule",
     r"& \multicolumn{2}{c}{\lr{H1}} & \multicolumn{2}{c}{\lr{H2}} \\", r"\cmidrule(lr){2-3}\cmidrule(lr){4-5}",
     r"\thead{مؤلفه} & \thead{کشف} & \thead{تکرار} & \thead{کشف} & \thead{تکرار} \\", r"\midrule"]
    + [" & ".join(r) + r" \\" for r in rows] + [r"\bottomrule", r"\end{tabular}", ""]), encoding="utf-8", newline="\n")
pts = []
for x, (hp, mode) in enumerate((("H1", "novel"), ("H1", "repeat"), ("H2", "novel"), ("H2", "repeat"))):
    v, r = (one(rd, hp_set=hp, eval_mode=mode, target="all", metric="poplift", component=c) for c in ("volume", "residual"))
    pts.append([x, v["value"], r["value"], float(v["ci_hi"]) - float(v["value"]), float(v["value"]) - float(v["ci_lo"]),
                float(r["ci_hi"]) - float(r["value"]), float(r["value"]) - float(r["ci_lo"])])
dat("rq2_components", ["x", "vol", "res", "vp", "vm", "rp", "rm"], pts)

ta = read("rq2_target_alignment")
rows, pts = [], defaultdict(list)
TL = {"all": "همه", "organic": "ارگانیک", "rec": "پیشنهادمحور"}
for hp in ("H1", "H2"):
    for i, t in enumerate(("organic", "rec", "all")):
        r = one(ta, hp_set=hp, eval_mode="novel", target=t)
        rows.append([rf"\lr{{{hp}}}", TL[t], fa(r["n_factored"], 0), fa(r["ndcg10_organic"], 4), fa(r["ndcg10_full_sub"], 4),
                     fa(r["d_ndcg10"], 4, True), ci(r["d_ndcg10_lo"], r["d_ndcg10_hi"], 4), pct(r["rel_change"], 0, True)])
        d, lo, hi = (1000 * float(r[k]) for k in ("d_ndcg10", "d_ndcg10_lo", "d_ndcg10_hi"))
        pts[hp].append([2 - i, d, hi - d, d - lo])
    if hp == "H1":
        rows.append("mid")
table("rq2_alignment", "llcccccc", ["پیکربندی", "هدف", "کاربر", r"\lr{Organic}", r"\lr{full\_sub}", "اختلاف", r"بازه‌ی \pct{95}", "نسبی"], rows)
for hp, p in pts.items():
    dat(f"rq2_alignment_{hp}", ["y", "d", "ep", "em"], p)

q = [r for r in read("rq2_by_organic_share") if r["hp_set"] == "H1" and r["eval_mode"] == "novel" and r["target"] == "all"]
dat("rq2_quartiles", ["x", "d", "ep", "em"],
    [[i, r["d_poplift10"], float(r["d_poplift10_hi"]) - float(r["d_poplift10"]), float(r["d_poplift10"]) - float(r["d_poplift10_lo"])]
     for i, r in enumerate(q)])

# ---------------------------------------------------------------- RQ3
dv = read("delta_vs_full")
rows = []
r = one(NA, hp_set="H1", scenario="full")
base = r
rows.append([r"\fa{0} (\lr{Full})", fa(r["ndcg@10"], 4), "—", fa(r["poplift@10"], 2), fa(r["head_share@10"], 2), fa(r["coverage@100"], 3), "—"])
for lam in ("0.25", "0.5", "1", "2", "4"):
    r = one(NA, hp_set="H1", scenario=f"rerank_{lam}")
    n = one(dv, hp_set="H1", scenario=f"rerank_{lam}", eval_mode="novel", target="all")
    p = one(dv, hp_set="H1", scenario=f"rerank_{lam}", eval_mode="repeat", target="all")
    cells = [rf"\fa{{{lam}}}", fa(r["ndcg@10"], 4), ci(n["d_ndcg10_lo"], n["d_ndcg10_hi"], 4), fa(r["poplift@10"], 2),
             fa(r["head_share@10"], 2), fa(r["coverage@100"], 3), ci(p["d_ndcg10_lo"], p["d_ndcg10_hi"], 4)]
    rows.append(([r"\rowcolor{softfocus}" + b(cells[0])] + [b(c) for c in cells[1:]]) if lam == "1" else cells)
table("rerank", "ccccccc", [r"$\lambda$", r"\lr{NDCG@10}", r"بازه‌ی $\Delta$ (کشف)", r"\lr{PopLift}", "سهم سر", r"\lr{Coverage@100}", r"بازه‌ی $\Delta$ (تکرار)"], rows)

tf = read("test_frontier")
for mode in ("novel", "repeat"):
    d = [r for r in tf if r["eval_mode"] == mode and r["hp_set"] == "H1"]
    d.sort(key=lambda r: float(r["lam"]))
    dat(f"frontier_{mode}", ["pl", "ndcg"], [[r["poplift@10"], 1000 * float(r["ndcg@10"])] for r in d])
    dat(f"frontier_hp_{mode}", ["pl", "ndcg"],
        [[r["poplift@10"], 1000 * float(r["ndcg@10"])] for h in ("H2", "H3", "H4") for r in tf
         if r["eval_mode"] == mode and r["hp_set"] == h and r["scenario"] == "full"])

rows = []
for hp, rank, reg, alpha, why in (("H1", 128, "0.1", 1, r"بهترین \lr{NDCG@10} در اعتبارسنجی"), ("H2", 64, "1", 10, r"بهترین پیکربندی با $\alpha=10$"),
                                  ("H3", 64, "0.1", 40, r"اثر $\alpha$ بزرگ"), ("H4", 128, "0.1", 10, r"\lr{H1} با $\alpha=10$")):
    r = one(NA, hp_set=hp, scenario="full")
    assert f"r{rank}_reg{reg}_a{alpha}_" in r["run_id"], r["run_id"]
    rows.append([rf"\lr{{{hp}}}", fa(rank, 0), rf"\fa{{{reg}}}", fa(alpha, 0), why, fa(r["ndcg@10"], 4), fa(r["poplift@10"], 2),
                 fa(r["head_share@10"], 2), fa(r["coverage@100"], 3)])
table("hp_sets", "lccclcccc", ["نام", "رتبه", r"$\lambda_{\mathrm{reg}}$", r"$\alpha$", "دلیل انتخاب", r"\lr{NDCG@10}", r"\lr{PopLift}", "سهم سر", r"\lr{Coverage@100}"], rows)

tu = sorted(read("tuning_frontier"), key=lambda r: -float(r["ndcg@10"]))
rows = []
for r in tu:
    c = [fa(r["rank"], 0), rf"\fa{{{float(r['regParam']):g}}}", fa(r["alpha"], 0), fa(r["ndcg@10"], 4), fa(r["recall@100"], 4),
         fa(r["coverage@100"], 3), fa(r["head_share@10"], 2), fa(r["poplift@10"], 2), fa(r["fit_s"], 0)]
    rows.append(c)
table("tuning", "ccccccccc", ["رتبه", r"$\lambda_{\mathrm{reg}}$", r"$\alpha$", r"\lr{NDCG@10}", r"\lr{Recall@100}", r"\lr{Coverage@100}", "سهم سر", r"\lr{PopLift}", "زمان برازش (ثانیه)"], rows)

# ---------------------------------------------------------------- seeds
sr = read("seed_robustness")
rows = []
for lab, t, m, c, d in (("اثر حجم بر \\lr{PopLift}", "all", "poplift", "volume", 3), ("اثر نوع داده بر \\lr{PopLift}", "all", "poplift", "residual", 3),
                        ("اثر نوع داده بر \\lr{NDCG}، هدف ارگانیک", "organic", "ndcg", "residual", 4),
                        ("اثر نوع داده بر \\lr{NDCG}، هدف پیشنهادمحور", "rec", "ndcg", "residual", 4)):
    r = one(sr, hp_set="H1", eval_mode="novel", target=t, metric=m, component=c)
    rows.append([lab] + [fa(r[k], d, True) for k in ("v_seed42", "v_seed43", "v_seed44", "v_seed42_sub43")]
                + [fa(r["mean_seeds"], d, True), fa(r["sd_seeds"], d)])
table("seeds", "lcccccc", ["کمیت", r"بذر \fa{42}", r"بذر \fa{43}", r"بذر \fa{44}", "نمونه‌ی کنترل دوم", "میانگین بذرها", "انحراف معیار"], rows)

# ---------------------------------------------------------------- performance
perf = read("perf")
f = lambda x: float(x or 0)
main = [r for r in perf if r["run_ts"] < "2026-12-04T06"]
extra = [r for r in perf if r["run_ts"] >= "2026-12-04T06" and r["script"] != "09_topk_timing.py"]
topk = [r for r in perf if r["script"] == "09_topk_timing.py"]
rows = []
for lab, rs in (("مجموعه‌ی اصلی آزمایش‌ها", main), (r"پایداری بذر، \lr{H3}، \lr{H4} و $\lambda\in\{2,4\}$", extra), (r"زمان‌سنجی \lr{top-K}", topk)):
    rows.append([lab, fa(len(rs), 0), fa(sum(f(r["wall_s"]) for r in rs) / 60, 1), fa(sum(f(r["shuffle_write_bytes"]) for r in rs) / 1e9, 1),
                 fa(sum(f(r["memory_spill_bytes"]) for r in rs) / 1e9, 1), fa(sum(f(r["disk_spill_bytes"]) for r in rs) / 1e9, 1)])
rows += ["mid", [b("جمع"), fa(len(perf), 0), fa(sum(f(r["wall_s"]) for r in perf) / 60, 1), fa(sum(f(r["shuffle_write_bytes"]) for r in perf) / 1e9, 1),
                 fa(sum(f(r["memory_spill_bytes"]) for r in perf) / 1e9, 1), fa(sum(f(r["disk_spill_bytes"]) for r in perf) / 1e9, 1)]]
table("perf_total", "lccccc", ["بخش", "گام ثبت‌شده", "زمان (دقیقه)", r"\lr{shuffle} (\lr{GB})", r"\lr{spill} حافظه (\lr{GB})", r"\lr{spill} دیسک (\lr{GB})"], rows)


def group(r):
    s, st = r["script"], r["step"]
    if s.startswith(("01", "02")):
        return 0
    if s.startswith("03"):
        return 1
    if st.startswith(("fit", "tune_fit")):
        return 2
    if st.startswith(("score", "tune_score", "recs", "crosscheck")):
        return 3
    if st.startswith("rerank"):
        return 4
    assert st.startswith("metrics"), st
    return 5


g = defaultdict(float)
for r in main:
    g[group(r)] += f(r["wall_s"]) / 60
dat("perf_groups", ["y", "min"], [[5 - k, round(g[k], 2)] for k in range(6)])
print("perf groups (min):", {k: round(v, 1) for k, v in sorted(g.items())}, "sum", round(sum(g.values()), 1))

tk = read("topk_timing")
rows = []
for m, lab in (("mapInPandas_numpy", r"\lr{mapInPandas + NumPy}"), ("recommendForUserSubset", r"\lr{recommendForUserSubset}")):
    r, p = one(tk, method=m), next(x for x in topk if m.split("_")[0] in x["step"])
    rows.append([lab, fa(r["wall_s"], 1), fa(1000 * f(r["wall_s"]) / f(r["n_users"]), 1), fa(f(r["shuffle_bytes"]) / 1e9, 2),
                 fa(f(p["memory_spill_bytes"]) / 1e9, 1), fa(f(p["disk_spill_bytes"]) / 1e9, 1)])
table("topk", "lccccc", ["روش", "زمان (ثانیه)", "میلی‌ثانیه برای هر کاربر", r"\lr{shuffle} (\lr{GB})", r"\lr{spill} حافظه (\lr{GB})", r"\lr{spill} دیسک (\lr{GB})"], rows)
print("wrote", len(list(OUT.iterdir())), "files to", OUT)
