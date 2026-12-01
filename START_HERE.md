# Start here: a guided tour of GigBid v2

Read this once from top to bottom, then open the files it points to. Everything runs on your
laptop with a fake AI, so nothing here costs money.

## 1. The idea in one picture

```
job post ──> three agents look at it at the same time
             • Analyst: what does the client want?
             • Risk: is it a scam, or a trick aimed at AI?
             • Fit: which of my past projects prove I can do this?
                 │
                 v
            SUPERVISOR  ── looks at what is done so far and picks the next worker ──┐
                 │   client research → pricing → writer → claim check → critic →    │
                 │   compliance (the critic may send a draft back, at most twice)   │
                 │ <────────────────────── each worker reports back ─────────────────┘
                 v
        STOP: a human approves, edits or rejects
                 │ approve
                 v
        submit, exactly once (even after a crash)
```

v1 ran those workers as a fixed chain. In v2 a **supervisor** decides each step from the state.
For example, it runs client research *before* deciding when a job looks borderline risky, and
it sends a human edit back through compliance only. The supervisor can never press "submit"
itself: there is simply no wire from it to the submit step.

## 2. Where things live (read in this order)

| # | Path | What it is |
|---|---|---|
| 1 | `data/` | `processed/jobs_real_*.json`: 30 **real** Upwork posts (Kaggle). `personas/fullstack_dev/`: the **synthetic** freelancer Ines (CV, 8 case studies, 3 repos, 6 reviews, 20 past proposals). `gigsim_seed/`: synthetic scams, injection jobs, clients, messages. |
| 2 | `gigsim/` | A fake marketplace, copied unchanged from the instructor kit. Never edit it (`scripts/check_gigsim_frozen.py`). |
| 3 | `mcp_servers/` | The tools. v2 uses **many small tools**: `get_client_spend`, `get_job_budget`, `grade_requirement`, `search_repos` ... (`docs/TOOLS.md`). |
| 4 | `rag/` | How evidence is found. `variants/v8_corrective.py` is the shipped design: a small LangGraph loop that grades evidence, re-asks weak requirements using a HyDE "ideal proposal" (`v7_hyde.py`), and refuses to claim what it can't find. |
| 5 | `agent/` | The brain. `graphs/bid_graph.py` is the picture above as code; `nodes/supervisor.py` holds the routing rules; `nodes/gate.py` holds the approval and the submit steps; `prompts/*.md` holds every instruction; `config.yaml` holds every setting. |
| 6 | `agent/nodes/client_research.py` | The signature extension (X4): a short brief on the client built from their marketplace history. |
| 7 | `evals/` | `runners/rag_eval.py` compares 7 retrieval variants for free; results are in `results/rag_eval.json`. |
| 8 | `tests/` | 18 automatic tests, all on the fake AI. |
| 9 | `docs/` | Architecture, data card, and one short decision record (ADR) per choice that differs from v1. |

## 3. Three things to be able to explain

1. **Approval is enforced by the graph, not by a prompt.** `approval_gate` calls LangGraph
   `interrupt()`. The only edge into `submit` starts from `approval_gate`, and it is taken only
   when the human sends `approve`. Test: `tests/unit/test_supervisor.py::test_router_has_no_submit_option`.
2. **Exactly-once submit.** The submit call carries an idempotency key (thread id + hash of the
   proposal). The test runs the job in one process, lets that process exit, then approves twice
   from new processes, and checks that exactly one proposal exists
   (`tests/integration/test_bid_graph.py::test_crash_and_resume_submits_exactly_once`).
3. **No made-up experience.** A requirement graded `none` (for example "Three.js / WebGL" for a
   persona who doesn't do 3D) gets no evidence ids. The writer is told it may not claim it, and
   the claim verifier deletes any claim that cites nothing real.

## 4. Try it

```bash
.venv/Scripts/python -m agent.cli run up-17707        # Shopify digital-download app (real post)
.venv/Scripts/python -m agent.cli approve job-up-17707
.venv/Scripts/python -m agent.cli run syn-02          # scam: skipped before any writing
.venv/Scripts/python -m pytest -q
```

## 5. Honest status

See the "Status (honest)" section of `README.md` for what is done and what is not.
