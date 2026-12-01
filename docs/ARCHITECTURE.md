# Architecture (v2)

```
 CLI / FastAPI (apps/api) / Arq worker (worker/)
             │  same runner: agent/runner.py
 ┌───────────┴──────────── bid graph (LangGraph StateGraph) ─────────────────┐
 │ AsyncSqliteSaver checkpointer · LangGraph SqliteStore (style + outcome)   │
 │ ToolHub: MCP sessions (in-memory or MultiServerMCPClient stdio)           │
 │          + per-agent allowlists of fine-grained tools                     │
 └──────┬──────────────────────┬───────────────────────────┬─────────────────┘
        │ MCP                  │ MCP                       │ MCP
  Portfolio server       Marketplace server            Workspace server
  10 read-only tools     15 tools (4 writes w/ idem    3 tools (local mock)
  V8+HyDE grade_req.     keys + dry_run), audit log
                               │ marketplace port (R1)
                   GigSimAdapter ── GigSim (frozen)   UpworkLiveAdapter (not connected)
```

## Bid graph: `agent/graphs/bid_graph.py`

```mermaid
graph TD
  S((START)) -->|Send| A[analyst]
  S -->|Send| R[risk_assessor]
  S -->|Send| F[fit_matcher]
  A --> SUP{supervisor}
  R --> SUP
  F --> SUP
  SUP --> CR[client_research X4] --> SUP
  SUP --> P[pricing] --> SUP
  SUP --> W[writer] --> SUP
  SUP --> V[verifier] --> SUP
  SUP --> C[critic] --> SUP
  SUP --> G[compliance] --> SUP
  SUP --> NA[needs_attention] --> E((END))
  SUP -->|skip / watch / blocked| E
  SUP --> H[approval_gate: interrupt]
  H -->|approve| X[submit: idempotency key] --> E
  H -->|edit| SUP
  H -->|reject| E
```

The supervisor's policy is in `agent/nodes/supervisor.py`. It is a deterministic function of
typed state, and its decision plus a one-line reason is written to `route` and to the trace:

| State | Next |
|---|---|
| step/token budget exceeded | `needs_attention` |
| no decision, risk ≥ max_risk/2, client known | `client_research` (research before deciding) |
| no decision | decide in place: skip/watch → END, bid → continue |
| bid, client known, no brief | `client_research` |
| no price | `pricing` (may downgrade to watch: below floor / Connects not worth it) |
| no draft, or critic sent it back (≤ 2) | `writer` |
| `verified_rev != draft_rev` | `verifier` |
| `critiqued_rev != draft_rev` | `critic` |
| `compliance_rev != draft_rev` | `compliance` (blocked → END) |
| otherwise | `approval_gate` |

Revision counters replace v1's fixed edges. A human edit bumps `draft_rev` and marks the text
as verified and critiqued, because the human owns it; compliance still has to re-check it, and
then the human approves again.

**Fixed, non-routable parts:** `approval_gate` and `submit`. `RouteDecision.next` has no
`submit` value, and the graph has no supervisor→submit edge.

## Why each agent exists

| Node | Why separate | Model |
|---|---|---|
| Job Analyst | Untrusted text → typed `JobSpec`; no tools, so injected text cannot trigger a call | small LLM |
| Risk Assessor | Runs on every job; regex scam/injection signals are a floor the LLM can't lower; uses `get_client_profile` + `get_client_spend` | small LLM + rules |
| Fit Matcher | Retrieval-heavy, independent of the analyst, so it runs in parallel; one `grade_requirement` per requirement | small LLM + V8 RAG |
| Supervisor | Picks the next worker from state; deterministic so the job post can't steer it | rules |
| Client Research (X4) | Client brief from 4 marketplace tools; feeds the decision (borderline risk) and the writer (talking point) | small LLM |
| Pricing | Explainable: client range, persona floor/target, market quantiles from 64k real rows, Connects expected value | rules |
| Writer | The only creative step; must list every claim with evidence ids; told which requirements are MISSING | larger LLM |
| Verifier | Labels claims; unsupported ones are removed before the critic sees the draft (B3) | small LLM |
| Critic | Separate judge of opening, grounding, length; loop bounded at 2 | larger LLM |
| Compliance | Policy pack: regex redaction first, LLM second; re-runs after human edits | rules + LLM |

## RAG (v2 design)

`rag/variants/v8_corrective.py` is a compiled LangGraph subgraph:
`retrieve (hybrid per requirement) → grade → [requery weak once] → grade → END`.

* **Grader:** a chunk is *strong* if its cosine similarity to `"title: requirement"` is ≥ 0.72
  **and** it shares ≥ 2 content terms with the requirement; *partial* if ≥ 0.66 and ≥ 1 term.
  The thresholds were calibrated on the dev split by printing the best chunk score per
  requirement for jobs with and without gold evidence. Relevant requirements clustered at
  0.70–0.82 with 2+ shared terms; off-domain ones mostly sat at 0.57–0.67.
* **Re-query (V7 HyDE):** for a weak requirement, the `hyde` LLM node writes an ideal proposal
  paragraph plus `key_terms`. That text retrieves *candidates*, but grading stays against the
  requirement. The first version graded against the hypothetical itself, and the false-claim
  rate on irrelevant jobs went up to 0.82. Grading against the requirement brought it down to
  0.19.
* **Refusal:** requirements still graded `none` carry no evidence ids. The Fit Matcher lists
  them as `missing` and the writer prompt forbids claiming them.

## State, trace and memory (C2)

`agent/state.py` keeps three things apart. Typed state holds what this job needs now. `trace`
is a per-thread list of every node, tool and routing reason, with the MCP audit log
(`data/processed/audit.jsonl`) as the durable copy. Long-term memory lives in the LangGraph
store and is written only by `agent/memory/promotion_rules.py` (style rules after 2 matching
edits, outcome stats after 3 outcomes per category).
