SHELL := /bin/bash
RUN = source env.sh && PYTHONPATH=src caffeinate -i python
.PHONY: ingest split audit baselines tune scenarios rerank report test
ingest:
	$(RUN) scripts/01_ingest.py
split:
	$(RUN) scripts/02_build_splits.py
audit:
	$(RUN) scripts/03_rq1_audit.py
baselines:
	$(RUN) scripts/04_baselines.py
tune:
	$(RUN) scripts/05_tune_als.py
scenarios:
	$(RUN) scripts/06_train_scenarios.py --phase test
rerank:
	$(RUN) scripts/07_rerank.py
report:
	$(RUN) scripts/08_report.py
test:
	source env.sh && PYTHONPATH=src pytest -q tests
