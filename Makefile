.PHONY: install seed test eval smoke e2e demo approve api web dev worker lint freeze
PY ?= .venv/Scripts/python

install:         ## venv inside the folder, Python 3.12
	uv venv --python 3.12 .venv && uv pip install --python .venv -e ".[dev]"

seed:            ## REAL Kaggle CSV (kept outside the repo) -> data/processed, then synthetic seed
	$(PY) scripts/prepare_jobs.py
	$(PY) scripts/build_seed.py

test:            ## fake LLM, 0 paid calls
	GIGBID_LLM=fake $(PY) -m pytest -q

eval:            ## offline retrieval eval, 0 paid calls -> evals/results/rag_eval.json
	GIGBID_LLM=fake $(PY) -m evals.runners.rag_eval --split all

smoke:           ## 30-job smoke eval + CI thresholds, fake LLM
	GIGBID_LLM=fake $(PY) -m evals.runners.smoke --jobs 30
	$(PY) scripts/check_eval_thresholds.py evals/results/smoke.json evals/thresholds.yaml

e2e:             ## Playwright browser tests (starts API + web itself)
	cd apps/web && npx playwright test

demo:            ## one real job end to end, stops at the approval interrupt
	$(PY) -m agent.cli run up-17707

approve:
	$(PY) -m agent.cli approve job-up-17707

api:
	$(PY) -m uvicorn apps.api.main:app --reload --port 8000

web:
	cd apps/web && npm run dev

dev:             ## API + web together
	$(MAKE) -j2 api web

worker:
	$(PY) -m arq worker.tasks.WorkerSettings

lint:
	$(PY) -m ruff check agent rag mcp_servers apps evals worker scripts tests

freeze:          ## re-freeze gigsim/ after an intentional policy update
	$(PY) scripts/check_gigsim_frozen.py --freeze
