# Runbook: GigBid v2

All commands run from the repo root on Windows (Git Bash). `PY=.venv/Scripts/python`.

## Start locally

```bash
$PY -m uvicorn apps.api.main:app --port 8000      # API (fake LLM unless GIGBID_LLM=open)
cd apps/web && npm run dev                         # web at http://localhost:5173
$PY -m arq worker.tasks.WorkerSettings             # optional background worker (needs Redis)
```

## Check health

| Check | Command | Expected |
|---|---|---|
| API | `curl localhost:8000/api/health` | `"api": "ok"` |
| Lint | `$PY -m ruff check agent rag mcp_servers apps evals worker scripts tests` | no errors |
| Unit + integration tests | `GIGBID_LLM=fake $PY -m pytest -q` | all pass, $0 |
| E2E tests | `cd apps/web && npx playwright test` | 6 pass; HTML report in `apps/web/playwright-report` |
| Smoke eval | `$PY -m evals.runners.smoke --jobs 30 && $PY scripts/check_eval_thresholds.py evals/results/smoke.json evals/thresholds.yaml` | thresholds pass |

## Common problems

| Symptom | Cause | Fix |
|---|---|---|
| Yellow "degraded" banner, jobs queued | Marketplace (GigSim / Upwork) unreachable | Worker `retry_degraded` retries every 10 min. Check `GIGSIM_BASE_URL`. |
| Run stuck before approval | LLM error or call cap hit | Check the API log (trace id). Raise `GIGBID_MAX_CALLS` or use `GIGBID_LLM=fake`. |
| 429 from Groq | Rate limit | Wait, or switch the profile in `agent/config.yaml` to a smaller model. |
| Approved twice | Not possible: submit uses an idempotency key | `tests/integration/test_bid_graph.py::test_crash_and_resume_submits_exactly_once` |
| Playwright tests time out | Several graph runs at once on one API | Config uses `workers: 1`. Do not raise it. |

## Recover after a crash

Runs are checkpointed (SQLite, or Postgres when `DATABASE_URL` is set). Restart the API: pending
approvals are still there. `agent.cli pending <thread>` shows one, and `agent.cli approve <thread>`
resumes it.

## Kill switch

Set `GIGBID_LLM=fake` and restart. No paid calls happen and nothing is submitted without a human
approval anyway.
