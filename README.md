<div align="center">

# 🎧 Feedback-Loop Contamination & Popularity Bias in Recommenders

### An audit and mitigation study on **Yambda-50M** with **PySpark ALS**

*ممیزی و کاهش آلودگی حلقه‌ی بازخورد و سوگیری محبوبیت در سیستم‌های پیشنهاددهنده با PySpark ALS*

<br>

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![PySpark](https://img.shields.io/badge/PySpark-4.3.0-E25A1C?logo=apachespark&logoColor=white)
![Java](https://img.shields.io/badge/Java-17-ED8B00?logo=openjdk&logoColor=white)
![Dataset](https://img.shields.io/badge/Dataset-Yambda--50M-FFCC00?logo=huggingface&logoColor=black)
![Mode](https://img.shields.io/badge/Spark-local%5B4%5D%20·%2016%20GB%20laptop-4C9A2A)
![Checks](https://img.shields.io/badge/automated%20checks-311%20passed-2EA44F)
![Tests](https://img.shields.io/badge/unit%20tests-7%20passed-2EA44F)

<br>

**47.8 M events · 10 K users · 934 K tracks · whole pipeline in 58 minutes on a laptop**

[**Key findings**](#-key-findings) ·
[**Method**](#-method-at-a-glance) ·
[**Results**](#-results) ·
[**3D Presentation**](#-interactive-3d-presentation--slides) ·
[**Run it**](#-reproduce) ·
[**فارسی**](#-خلاصه-به-فارسی)

</div>

---

## 💡 The idea in one minute

A music app recommends tracks → users listen to them → those listens become the training data for the **next** model.
That loop can quietly teach a model to repeat what the old system already showed, and to over-recommend what is already popular.

Most datasets cannot tell a *recommended* listen from a *self-discovered* one. **Yambda can**: every event carries an `is_organic` flag.
We use it to measure the contamination directly instead of simulating it.

```mermaid
flowchart LR
    A[🎵 Recommender shows tracks] --> B[👤 User listens]
    B --> C[(📝 Logged as training data)]
    C --> D[🤖 Next model learns from it]
    D --> A
    B -. "is_organic = 1<br/>user found it themselves" .-> E[✅ Clean signal]
    B -. "is_organic = 0<br/>came from a recommendation" .-> F[⚠️ Possibly contaminated]
```

## ❓ Research questions

| | Question | Short answer |
|:-:|---|---|
| **RQ1** | Is recommendation-driven listening more popularity-skewed than organic listening? | **No** – and 87 % of the small gap is a user-mix effect |
| **RQ2** | Does training ALS on organic-only data reduce popularity bias? | **No, it increases it** – but the model predicts self-discovered listens **35 % better** |
| **RQ3** | Can we cut bias without losing accuracy? | **Yes** – a one-line popularity-penalty re-rank |

## 🔑 Key findings

<table>
<tr>
<td width="33%" valign="top">

### 🔍 RQ1 · The data is not the villain
Consumption from recommendations is **not** more popular than organic consumption (Gini 0.911 vs 0.897; head share 18.8 % vs 21.3 %).
Within the same user the two are almost identical.

</td>
<td width="33%" valign="top">

### 🧪 RQ2 · Volume ≠ contamination
Dropping rec-driven data raises PopLift by **+0.30** – but **⅔ of that is just having less data** (volume-matched control `full_sub`).
Only **+0.10** is a real data-type effect.

</td>
<td width="33%" valign="top">

### 🛠️ RQ3 · A cheap fix works
Re-ranking with λ = 1 cuts PopLift **1.66 → 1.09**, head share **61 % → 49 %**, lifts coverage **+30 %** – with **no significant NDCG loss**.

</td>
</tr>
</table>

> **A subtle one:** the official benchmark mostly rewards *replay*. A trivial "play your last 100 tracks" list scores NDCG@10 **0.147** vs **0.039** for tuned ALS (3.8×), because 66 % of next-day target pairs are repeats. We therefore also report a **discovery** mode where already-heard tracks are masked.

## 🧭 Method at a glance

```mermaid
flowchart TD
    R[(Yambda-50M<br/>47.8 M events)] --> S[Global Temporal Split<br/>300 d train · 30 min gap · 1 d test]
    S --> P["Listen+ pairs (≥ 50 % played)<br/>rating = log1p(n_org + w · n_rec)"]
    P --> F[Full · w = 1]
    P --> H[dw_0.5 · w = 0.5]
    P --> O[Organic · w = 0]
    P --> V["full_sub · volume-matched control"]
    F --> RR["Re-rank<br/>score − λ · log pop"]
    F & H & O & V & RR --> E["Evaluate<br/>NDCG · Recall · Coverage · PopLift · head share"]
    E --> B["Paired bootstrap · 1 000 resamples<br/>3 ALS seeds"]
```

| Scenario | What it is | Why |
|---|---|---|
| **Full** | ALS on all Listen+ pairs | the production-like model |
| **dw_0.5** | rec-driven listens down-weighted ×0.5 | soft decontamination |
| **Organic** | ALS on organic listens only (w = 0) | the "clean" model |
| **full_sub** | random per-user subsample of *all* data, same size as Organic | separates **volume** from **type** |
| **Re-rank** | top-500 of Full re-scored with a popularity penalty, λ ∈ {0.25 … 4} | post-hoc mitigation |

Baselines: `Random`, `MostPop`, `MostPop-org`, `Recency`.
Two eval modes: **repeat** (official protocol) and **novel** (seen items masked). Three targets: `all`, `organic`, `rec`.

**Metric to remember — PopLift** = mean popularity of recommended items ÷ mean popularity of the user's own history − 1.
`0` means "recommends as popular as you listen"; `1.66` means **2.66×** more popular.

## 📊 Results

### Sanity check against the paper
| Model | Ours (official protocol) | Paper | Ratio |
|---|:-:|:-:|:-:|
| ALS (Full, H1) NDCG@10 | 0.0385 | 0.0407 | **94 %** |
| MostPop NDCG@10 | 0.0166 | 0.0186 | 89 % |

### RQ1 – the long tail looks the same on both sides
<p align="center"><img src="figures/rq1_longtail.png" width="46%"> <img src="figures/rq1_decomposition.png" width="46%"></p>

### RQ2 – volume vs. data type (discovery mode, 3 435 users)
| Component | Δ PopLift | 95 % CI |
|---|:-:|:-:|
| Organic − Full (total) | **+0.30** | [0.25, 0.35] |
| ↳ volume effect (`full_sub` − Full) | +0.20 | [0.18, 0.23] |
| ↳ residual data-type effect (Organic − `full_sub`) | +0.10 | [0.05, 0.15] |

<p align="center"><img src="figures/rq2_components.png" width="46%"> <img src="figures/rq2_target_alignment.png" width="46%"></p>

The organic model is **+35 %** better on self-discovered targets and **−39 %** worse on rec-driven ones: the recommendation-driven data teaches a model to **imitate the previous recommender**.

### RQ3 – the accuracy / bias frontier (discovery mode)
| λ | NDCG@10 | PopLift | Head share | Coverage@100 |
|:-:|:-:|:-:|:-:|:-:|
| 0 (Full) | 0.0136 | 1.66 | 0.61 | 0.047 |
| 0.5 | 0.0134 | 1.38 | 0.55 | 0.053 |
| **1** | **0.0139** | **1.09** | **0.49** | **0.061** |
| **2** | **0.0141** | **0.53** | **0.35** | **0.074** |
| 4 | 0.0118 | −0.48 | 0.08 | 0.083 |

<p align="center"><img src="figures/test_frontier.png" width="70%"></p>

Raising ALS's `alpha` is a second lever: H4 (α = 10) keeps almost the same NDCG as H1 with ~45 % lower PopLift.

## ⚡ Big-data side

| Stage | Time | Shuffle |
|---|:-:|:-:|
| Ingest + report (47.8 M rows) | 20 s | 0.6 GB |
| ALS rank 64 · 10 iters | 70–90 s | 4.9 GB |
| ALS rank 128 | ~225 s | 9.7 GB |
| Top-100 for all users — **our `mapInPandas` + NumPy** | **16.8 s** | 0.3 GB |
| Top-100 — Spark `recommendForUserSubset` | 61.9 s | 0.1 GB |
| **Whole pipeline** | **≈ 58 min** | **122 GB · 0 spill** |

<p align="center"><img src="figures/perf_stages.png" width="60%"></p>

Our distributed top-K broadcasts float32 item factors and ranks with `argpartition` inside `mapInPandas` – **3.7× faster** than the built-in call, with identical output.

## 🎬 Interactive 3D Presentation & Slides

Built as a **single self-contained offline HTML + Three.js deck** (zero CDN, zero server — download and open directly in Chrome or Edge), paired with an editable Persian PowerPoint and a 13-page PDF backup.

<p align="center">
  <img src="figures/web3d_cover.png" width="84%" alt="Interactive 3D Presentation Cover — Yambda-50M PySpark ALS">
</p>
<p align="center">
  <img src="figures/web3d_loop.png" width="46%" alt="3D Feedback Loop Visualization">
  &nbsp;
  <img src="figures/web3d_rerank.png" width="46%" alt="Interactive λ Popularity-Penalty Reranking Frontier">
</p>

| Deliverable | Format | What's inside |
|---|---|---|
| 📄 **[Final Report (Persian)](report/Yambda_Final_Report_FA.pdf)** | 23-page LaTeX `.pdf` | Full academic report generated directly from verified CSVs (`report/report.tex` + `build_tables.py`). |
| 🌐 **[Interactive 3D Web Deck](slides/web3d/Yambda_3D_Presentation.html)** | Single offline `.html` (1.1 MB) | 13 main slides + 18 Q&A appendix slides (`G`), live `λ` / angle / NDCG controls, calm screen-share mode (`M`), built-in teleprompter (`S`) + Q&A drawer (`D`). Source in [`slides/web3d/`](slides/web3d/README.md). |
| 📊 **[Final PowerPoint Deck](slides/Yambda_Final_Presentation_FA.pptx)** | Editable `.pptx` (Persian RTL) | 13 active slides + 22 hidden Q&A backup slides (35 total), conversational speaker notes. |
| 📑 **[Active-Only PDF Backup](slides/Yambda_Final_Presentation_FA.pdf)** | 13-page `.pdf` | Instant preview directly in GitHub or upload-ready for online classes. |

## 🗂️ Repository layout

```text
src/fbloop/        16-module package: ingest, split, ALS, metrics, rerank, reporting …
scripts/           01_ingest → 09_topk_timing  (run in order)
results/           metrics.csv · SUMMARY.md · tables/ · runs.jsonl · checks.jsonl
figures/           all analysis plots + 3D presentation previews
report/            final 23-page Persian LaTeX report + PDF (Yambda_Final_Report_FA.pdf)
slides/            interactive 3D HTML deck (web3d/) · final Persian PPTX & 13-page PDF
docs/              ARCHITECTURE · REVIEW_1/2 · IMPLEMENTATION_NOTES · CHANGES_v2
                   explainer/ (29-page Persian guide) · proposal/ (Persian proposal)
data/              data/README.md (download + license); raw data is git-ignored
logs/              raw run logs (provenance; see logs/README.md)
tests/             unit tests for the metrics
```

| Script | Does |
|---|---|
| `01_ingest` | read Parquet, validate, event statistics |
| `02_build_splits` | GTS, Listen+, dislike removal, pair aggregation |
| `03_rq1_audit` | organic vs rec-driven popularity audit |
| `04_baselines` | Random / MostPop / MostPop-org / Recency |
| `05_tune_als` | 8 hyper-parameter combos on validation |
| `06_train_scenarios` | Full / dw_0.5 / Organic / full_sub × H1–H4 × 3 seeds |
| `07_rerank` | popularity-penalty re-ranking |
| `08_report` | bootstrap CIs, decomposition, tables, figures |
| `09_topk_timing` | `mapInPandas` vs `recommendForUserSubset` |

## 🚀 Reproduce

Requires **Java 17** and Python 3.12. Hardware used: Apple Silicon, 16 GB RAM.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/download_data.py            # fetches multi_event.parquet from Hugging Face

export PYTHONPATH=src
python scripts/01_ingest.py
python scripts/02_build_splits.py
python scripts/03_rq1_audit.py
python scripts/04_baselines.py
python scripts/05_tune_als.py
python scripts/06_train_scenarios.py --phase test
python scripts/07_rerank.py
python scripts/08_report.py
pytest -q tests
```

`make ingest split audit baselines tune scenarios rerank report test` runs the same steps (set `JAVA_HOME` in `env.sh` first).
Every number above is traceable to a CSV in `results/tables/`; a plain-language digest is in [`results/SUMMARY.md`](results/SUMMARY.md).

## ✅ Quality control

- **311 automated checks** logged during runs (`results/checks.jsonl`), 7 unit tests for the metrics.
- **Two independent expert reviews** of design and results ([REVIEW_1](docs/REVIEW_1.md), [REVIEW_2](docs/REVIEW_2.md)) – 10 issues found, all fixed and re-run.
- Official-protocol replication within 6 % of the published number.
- Paired bootstrap CIs (1 000 resamples) and 3 ALS seeds; seed SD of PopLift ≈ 0.006.

## ⚠️ Limitations

One test day only · no impression logs (we see consumption, not exposure, so findings are correlational) · offline evaluation only · Gini saturates (~0.99) so we lean on PopLift/head share · a single algorithm family (ALS).

## 📄 License

**All rights reserved.** See [`LICENSE`](LICENSE). The Yambda-50M dataset is subject to its own license; see the [Hugging Face dataset card](https://huggingface.co/datasets/yandex/yambda). The paper and references are cited, not redistributed.

## 📚 Learn more

- 📄 **[Final Persian Report (23-page LaTeX PDF)](report/Yambda_Final_Report_FA.pdf)** ([LaTeX source](report/report.tex))
- 🎬 **[Interactive 3D Web Presentation](slides/web3d/Yambda_3D_Presentation.html)** ([source & controls](slides/web3d/README.md)) · **[Final PowerPoint](slides/Yambda_Final_Presentation_FA.pptx)** · **[13-page PDF](slides/Yambda_Final_Presentation_FA.pdf)**
- 📘 **[Complete Persian guide (Word)](docs/explainer/Yambda_Project_Guide_FA.docx)** · [PDF](docs/explainer/Yambda_Project_Guide_FA.pdf) – the whole project from first principles, 29 pages.
- 📝 **[Persian proposal](docs/proposal/Yambda_Project_Proposal_FA.docx)** – one-page proposal: problem, research questions and hypotheses, data, method, technology ([PDF](docs/proposal/Yambda_Project_Proposal_FA.pdf)).
- 🏗️ [Architecture](docs/ARCHITECTURE.md) · [Implementation notes](docs/IMPLEMENTATION_NOTES.md) · [Docs index](docs/README.md)
- 🗃️ Dataset: [yandex/yambda](https://huggingface.co/datasets/yandex/yambda) · Paper: Ploshkin et al., *Yambda-5B*, [arXiv:2505.22238](https://arxiv.org/abs/2505.22238)
- ALS for implicit feedback: Hu, Koren & Volinsky, *Collaborative Filtering for Implicit Feedback Datasets*, ICDM 2008.

## 🇮🇷 خلاصه به فارسی

<div dir="rtl">

سیستم‌های پیشنهاددهنده از رفتار کاربران یاد می‌گیرند؛ ولی بخشی از این رفتار خودش نتیجه‌ی پیشنهادهای قبلی همان سیستم است (**حلقه‌ی بازخورد**). دیتاست Yambda برای هر رویداد مشخص می‌کند از پیشنهاد آمده یا کاربر خودش آهنگ را پیدا کرده (`is_organic`)، پس می‌توان آلودگی را مستقیم اندازه گرفت.

- **RQ1:** مصرف پیشنهادمحور از مصرف organic پرطرفدارتر نیست؛ ۸۷٪ تفاوت کوچک موجود فقط از ترکیب کاربران می‌آید.
- **RQ2:** آموزش روی داده‌ی organic سوگیری را بیشتر می‌کند (+۰٫۳۰)، اما دو سوم آن صرفاً اثر کمتر شدن حجم داده است. در عوض مدل organic آهنگ‌هایی را که کاربر خودش پیدا می‌کند ۳۵٪ بهتر پیش‌بینی می‌کند.
- **RQ3:** بازرتبه‌بندی ساده با جریمه‌ی محبوبیت (`λ = 1`)، سوگیری را از ۱٫۶۶ به ۱٫۰۹ می‌رساند و پوشش کاتالوگ را ۳۰٪ بیشتر می‌کند، بدون افت معنادار دقت.
- **کلان‌داده:** کل خط لوله روی یک لپ‌تاپ ۱۶ گیگابایتی در ۵۸ دقیقه با صفر spill اجرا می‌شود و top-100 با `mapInPandas` + `NumPy` ۳٫۷ برابر سریع‌تر از تابع داخلی Spark است.

📄 گزارش نهایی (۲۳ صفحه): [`report/Yambda_Final_Report_FA.pdf`](report/Yambda_Final_Report_FA.pdf) · 🎬 ارائه‌ی تعاملی سه‌بعدی: [`slides/web3d/Yambda_3D_Presentation.html`](slides/web3d/Yambda_3D_Presentation.html) · اسلاید PDF: [`slides/Yambda_Final_Presentation_FA.pdf`](slides/Yambda_Final_Presentation_FA.pdf) · راهنمای کامل فارسی: [`docs/explainer/Yambda_Project_Guide_FA.docx`](docs/explainer/Yambda_Project_Guide_FA.docx)

</div>

## 👥 Authors

**Erfan Shafiei Moghaddam** ([@ErfanShm](https://github.com/ErfanShm)) · **Reyhaneh Hadipour** ([@ReyhaneHp](https://github.com/ReyhaneHp))

*Big Data Analytics course project · Fall 2026*
