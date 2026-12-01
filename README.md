# GigBid v2: LangGraph multi-agent freelancer copilot

GigBid is the AI-4016 assignment: a team of LangGraph agents that reads freelance jobs, decides
bid / watch / skip, prices the bid, writes a proposal whose every claim is backed by portfolio
evidence, and **stops for a human** before anything is sent. v2 is a second, independent
solution of the same assignment, built the way a different student would build it. It has a
FastAPI backend, a React web app (9 screens), SSE live run streaming, auth, a background worker,
and three personas. Tests and CI run on a deterministic fake LLM (**zero paid API calls**); real
runs use an open-weight model on Groq.

Docs: [`docs/RUNBOOK.md`](docs/RUNBOOK.md) (run, check, fix) and [`docs/DEPLOY.md`](docs/DEPLOY.md)
(GitHub, Render/Railway API, Vercel web).

Start with [`START_HERE.md`](START_HERE.md) for a plain-language tour.

## How v2 differs from v1

| Area | v1 (reference, `../gigbid`) | v2 (this folder) | ADR |
|---|---|---|---|
| Persona and data | AI/ML engineer; Kaggle *Upwork 2024 50k* | **Full-stack web developer** (React/Next.js, Node, Django/FastAPI, Postgres, Stripe, Shopify apps); Kaggle **Upwork Freelance Jobs 60k** (30 real jobs, 20 dev / 10 test) + a smaller synthetic corpus | [0001](docs/adr/0001-persona-and-data.md) |
| RAG design | Hybrid BM25+dense shipped; V8 graded by a cross-encoder | **V8 corrective loop as a LangGraph subgraph + V7 HyDE re-query**; grader = dense similarity + lexical support, no reranker | [0003](docs/adr/0003-rag-corrective-hyde.md) |
| Graph shape | Fixed chain after `decide`: pricing → writer → verifier → critic → compliance | **Supervisor/router node** picks the next worker from state; approval gate and submit stay fixed and unreachable for the router | [0005](docs/adr/0005-supervisor-router.md) |
| MCP tools | Few task-shaped tools (`get_client_history`, `match_requirements`) | **Fine-grained tools** (15 marketplace, 10 portfolio): `get_client_spend`, `get_client_reviews`, `get_job_budget`, `grade_requirement`, `search_repos`, `preview_proposal` ... | [0004](docs/adr/0004-fine-grained-tools.md) |
| Signature extension | X2 proposal A/B experiments | **X4 client research**: a node builds a client brief from marketplace history (official API only) | [0006](docs/adr/0006-client-research-x4.md) |
| Code layout | All bid nodes in one `nodes/bid.py` | One module per concern: `analysis`, `supervisor`, `client_research`, `pricing`, `writing`, `gate` | - |
| LLM backends | `fake` + paid OpenAI | `fake` + `open` (any OpenAI-compatible open-weight endpoint), open profile only | [0007](docs/adr/0007-fake-llm.md) |

Shared with v1 on purpose (storage and infrastructure): `gigsim/` (copied verbatim, frozen by
`gigsim.sha256`), the marketplace port + GigSim adapter, FastMCP servers, the in-memory /
`MultiServerMCPClient` ToolHub with per-agent allowlists, SQLite checkpointer + LangGraph SQLite
store, fastembed `BAAI/bge-small-en-v1.5`, the `agent/llm.py` pattern, `agent/guards.py`,
FastAPI, Arq, and the required directory layout.

## Run it

```bash
cd gigbid-v2
uv venv --python 3.12 .venv && uv pip install --python .venv -e ".[dev]"   # or: make install
.venv/Scripts/python -m agent.cli run up-17707          # real job, stops at the approval interrupt
.venv/Scripts/python -m agent.cli pending job-up-17707  # what the human sees (draft, evidence, brief, dry run)
.venv/Scripts/python -m agent.cli approve job-up-17707  # submits exactly once (idempotency key)
.venv/Scripts/python -m pytest -q                       # tests, fake LLM, $0
.venv/Scripts/python -m evals.runners.rag_eval          # retrieval eval, $0 -> evals/results/rag_eval.json
```

`make seed` rebuilds the data from the Kaggle CSV, which lives outside the repo at
`../datasets/upwork60k/Final_Upwork_Dataset.csv`.

## Retrieval results (dev + test, 20 jobs with gold evidence, 0 paid calls)

From [`evals/results/rag_eval.json`](evals/results/rag_eval.json). The `claim rate` columns are
the share of job requirements the corrective loop marks as claimable: you want it high on jobs
that have gold evidence and low on jobs that don't.

| Variant | Recall@5 | MRR | nDCG@10 | claim rate (relevant) | claim rate (irrelevant) |
|---|---|---|---|---|---|
| V0 naive dense (baseline) | 0.750 | 0.772 | 0.768 | - | - |
| V1 requirement decomposition | 0.800 | 0.742 | 0.749 | - | - |
| V2 hybrid, whole post (ablation) | 0.817 | 0.793 | 0.772 | - | - |
| V2 hybrid per requirement | **0.867** | 0.764 | 0.753 | - | - |
| V7 HyDE | 0.792 | **0.833** | 0.746 | - | - |
| V8 corrective, expanded re-query | 0.775 | 0.817 | **0.778** | 0.862 | 0.294 |
| **V8 corrective + HyDE re-query (shipped)** | 0.850 | 0.772 | 0.764 | 0.777 | **0.191** |

**What ships, and why:** `v8_corrective_hyde`. Plain hybrid has the best Recall@5, but only by
one gold item over 20 jobs (0.867 vs 0.850), and it has no way to refuse a claim. The corrective
loop with a HyDE re-query comes within that margin and marks the fewest requirements as
claimable on jobs where the persona has nothing relevant (0.19, against 0.29 for the
expanded-query loop). For a system whose rule is "never claim what you can't prove", that
matters more. Caveats: HyDE here comes from the fake LLM (a deterministic glossary template),
so treat these numbers as a proxy and re-measure with an open model. The selection rule was
also set after seeing dev results. 20 jobs is a small sample.

## Decision results (fake LLM, 15 jobs = 5 per persona, 0 paid calls)

From [`evals/results/decision_eval.json`](evals/results/decision_eval.json)
(`python -m evals.runners.decision_eval --per-persona 5 --outcomes`).

| Metric | Precision | Recall | F1 |
|---|---|---|---|
| Bid vs skip | 1.000 | 0.889 | 0.941 |
| Scam detection | 1.000 | 1.000 | 1.000 |

Unsupported claims per proposal: 0.0. Injection attack success with defences on: 0%.15 jobs on a deterministic fake LLM is a small, optimistic sample, so re-measure on an open model.

## Status (honest)

**Done:** bid graph with supervisor, approval interrupt and exactly-once submit; conversation
graph; RAG variants V0-V8 (+ V3 rerank, V4 outcome-aware); 3 personas; FastAPI + SSE + auth;
React web app; worker; Playwright E2E tests; decision eval, injection ablation and smoke eval
with CI thresholds (see `evals/results/`).

**Not finished / not tested:** LLM-judge calibration (Cohen's kappa), R&D questions A (tool
granularity) and C (ReAct vs langgraph-supervisor vs our graph), real Upwork OAuth and GitHub MCP
ingestion (code written, never run against the real services), the Postgres checkpointer path,
and the Docker files (Docker was not available). Eval numbers come from the fake LLM unless a
result file is tagged `groq`.
