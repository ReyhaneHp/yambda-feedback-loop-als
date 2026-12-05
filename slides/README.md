# Slides — Yambda feedback loop & popularity bias

**Source deck:** [`slides.pptx`](slides.pptx) — 16 slides, starter deck
**PDF backup:** [`slides-backup.pdf`](slides-backup.pdf)
**Builder:** [`build_deck.py`](build_deck.py) — regenerates the deck from `../figures/`
**Language:** bilingual — Persian titles/narrative, English technical bullets
**Course:** Big Data — presentation 8 Dey 1405 = 2026-12-29

## Editing

This is the single source of truth for the deck. Update the `.pptx` here (or edit `build_deck.py` and run `python build_deck.py`), then re-export the PDF. The course-level run-of-show, checklist and Q&A live in the course folder (`BigData/presentations/2026-12-29-yambda-als/`), not here.

## Deck outline

1. Title + the feedback loop
2. Three research questions
3. Yambda-50M dataset
4. PySpark pipeline
5. Spark engineering / performance
6. Scenarios + the `full_sub` control
7. Metrics and protocol
8. Sanity check vs the paper
9. RQ1: data audit
10. RQ2: volume vs data type
11. RQ2: what the model learns
12. RQ3: re-rank frontier
13. RQ3: hyper-parameter lever
14. Limitations + lessons
15. Conclusion + paper potential

The full written guide is at [`../docs/explainer/Yambda_Project_Guide_FA.docx`](../docs/explainer/Yambda_Project_Guide_FA.docx); the results digest is [`../results/SUMMARY.md`](../results/SUMMARY.md).
