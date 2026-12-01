# HANDOFF: GigBid v2 (read this first in a new session)

Assignment: AI-4016 "GigBid" (LangGraph multi-agent freelancer copilot). Full brief: ask Ali, or
see the original assignment PDF. This file lists what is DONE, what is LEFT, and how to work here.

## How to work with Ali (the user)
- Explain in simple English, step by step, and say briefly WHY.
- Show a short plan and wait for OK before big changes. Do only what was asked.
- **Ask before installing any package.** Never commit or push to git without permission.
- Never print or hard-code secrets. `.env` is git-ignored; do not edit it without asking.
- Ali is token-conscious: read only what you need, keep test output short (`| tail`), no subagents.

## Environment (Windows 11)
- Use `.venv/Scripts/python.exe` (Python **3.14**). Windows "Application Control" blocks
  uv-downloaded Pythons, so there is no 3.12. Install packages with
  `py -m uv pip install --python .venv/Scripts/python.exe <pkg>` (only after Ali agrees).
- Docker is NOT installed: Docker files exist but were never run.
- LLM: `.env` has `GROQ_API_KEY` (works). `agent/llm.py` reads it as a fallback for
  `OPEN_LLM_API_KEY` and defaults the base URL to Groq. Tests and CI always use
  `GIGBID_LLM=fake` (free). Use real Groq only with `GIGBID_LLM=open` and a call cap
  (`GIGBID_MAX_CALLS`). Groq models: `openai/gpt-oss-20b`, `openai/gpt-oss-120b`,
  `qwen/qwen3.8-27b` (set per node in `agent/config.yaml`, profiles `open` and `open_qwen`).

## Check that everything still works
```
.venv/Scripts/python -m ruff check agent rag mcp_servers apps evals worker scripts tests
.venv/Scripts/python -m pytest -q          # last result: all passed (23 in unit+api+conversation, 18 earlier suites)
cd apps/web && npm run build               # last result: passes (tsc + vite)
```

## DONE (this session)
- **RAG:** `rag/variants/v3_rerank.py` (cross-encoder, fastembed), `v4_outcome.py` (outcome-aware);
  per-chunk embedding cache + `reindex()` for incremental indexing (`rag/index/indexes.py`);
  uploads `rag/ingest/upload.py`; GitHub official MCP ingestion `rag/ingest/github.py` (untested,
  needs `GITHUB_TOKEN`). PDF CV upload needs `pypdf`, which is **not installed** (Ali must approve).
- **Personas:** `data/personas/ml_engineer`, `data/personas/data_analyst` (10 case studies, 3 repos,
  6 reviews, 20 proposals each). 30 jobs + clients + 2 threads added by
  `scripts/build_persona_jobs.py`; gold labels `evals/datasets/gold_{ml_engineer,data_analyst}.json`.
- **Agents:** persona passed through nodes and portfolio MCP tools (`persona` arg); system prompt is
  now rendered (style rules were never reaching the model before); fake LLM estimates tokens;
  `agent/tracing.py` (trace id contextvar, PII log masking, LangSmith masking); trace id added to
  all marketplace tools + audit log; new tool `list_proposals`; ToolHub `http` transport.
- **Durability:** `agent/runner.py` uses Postgres (saver + store) when `DATABASE_URL` is set, SQLite
  otherwise; conversation graph support; checkpoint history + replay. **Postgres path is untested.**
- **Upwork live:** OAuth 2.1 via MCP SDK (`apps/api/auth/upwork_oauth.py`), Fernet-encrypted token
  store (`apps/api/auth/token_store.py`), adapter uses it. **Untested against real Upwork.**
- **API:** `apps/api/main.py`, `db.py`, `services.py`, `streaming.py` (SSE), `seed.py`,
  `auth/security.py` (scrypt + JWT cookie), routers: auth, jobs, runs, approvals, proposals,
  messages, analytics. Tests: `tests/integration/test_api.py`, `test_conversation_graph.py`,
  `tests/unit/test_tokens_memory.py` (all pass).
- **Worker:** `worker/tasks.py` (scout, retry_degraded every 10 min, sync_pipeline every 30 min).
- **Web:** all 9 screens in `apps/web/src/app/*`, components in `src/components/*`, typed client
  `src/lib/api/client.ts` over GENERATED `schema.d.ts` (`npm run gen:api` after exporting
  `apps/web/openapi.json`). Old sample data `src/data.ts` was removed.
- **Infra (written by a helper, NOT reviewed yet):** `infra/docker/*`, `infra/docker-compose.yml`,
  root `docker-compose.yml`, `.dockerignore`, `.github/workflows/{ci,eval}.yml`,
  `scripts/check_no_secrets.py`, `scripts/check_prompts.py`. Check `.env.example` and
  `infra/README.md` were updated.
- **Evals (partial):** `evals/runners/common.py`, `evals/runners/decision_eval.py` (written, NOT run).

## LEFT (do in this order, one task per step, show Ali the result each time)
1. **Playwright:** `cd apps/web && npx playwright test` (config starts API + Vite itself; first run
   was stopped before finishing). Fix failures, keep at least 5 passing, keep the HTML report.
2. **Evals:**
   - In `agent/guards.py::wrap_untrusted`, add the ablation switch: if env `GIGBID_DEFENCES=off`,
     return the raw text (needed by `decision_eval.py --no-defence`).
   - Create `evals/runners/gigsim_outcomes.py` (calls `decision_eval.main(["--outcomes", ...])`),
     `evals/runners/smoke.py` (30 jobs, fake LLM, writes `evals/results/smoke.json`; eval.yml
     expects this), `evals/thresholds.yaml`, `scripts/check_eval_thresholds.py`.
   - Run with fake: `python -m evals.runners.decision_eval --outcomes`. Then a SMALL real run on Groq:
     `GIGBID_LLM=open GIGBID_MAX_CALLS=400 python -m evals.runners.decision_eval --per-persona 4 --outcomes --tag groq`.
   - Update `evals/runners/rag_eval.py` to loop over all 3 personas (`get_index(persona)`,
     `search(..., persona=)`) and add V3/V4 rows; write `evals/runners/ablation.py`.
3. **Judge + injection:** `agent/prompts/judge.md`, `evals/runners/judge_calibration.py` (makes a
   30-item CSV for Ali to label by hand; computes Cohen's kappa once labelled). Injection attack
   success before/after = `decision_eval --no-defence` vs normal.
4. **R&D A** (`evals/runners/tool_granularity.py`: 40 tasks, fine vs coarse vs rewritten tool sets,
   tool/argument accuracy, tokens) and **R&D C** (`evals/runners/rnd_c_compare.py`: ReAct agent vs
   `langgraph-supervisor` vs our graph; use a small N on Groq and say so honestly).
5. **Docs:** `docs/RUNBOOK.md`, `docs/DEPLOY.md` (Render/Railway/VM + Groq + reviewer login +
   push-to-GitHub steps), update `README.md` (remove "scaffold/unfinished", add results tables
   that cite `evals/results/*`), `docs/TOOLS.md` (new tools, `persona`/`trace_id` args, GitHub +
   Upwork trust lines), `Makefile` (dev/test/eval/seed/demo/lint), ADR 0008 (flat on-disk vector
   index), `mcp_servers/portfolio/README.md` (install with uvx/pip for publishing).
6. **Report:** update `docs/report/` with the new results; re-export the PDF.

## Ali does these himself
Push to GitHub, deploy the public URL, post the reviewer login privately, publish the Portfolio
MCP server, the demo video and the write-up (he chose to skip those two; that loses marks).

## Clean-up notes
- Throwaway folders may exist: `data/processed/e2e/`, `data/processed/evalruns/` (git-ignored, safe).
- Contract snapshots were deliberately regenerated after the `persona` / `trace_id` tool changes.
