# ADR 0004: Fine-grained MCP tools

**Status:** accepted. **Differs from v1** (few task-shaped tools such as `get_client_history`
and `match_requirements`).

**Decision.** Many small, single-purpose tools: 15 on the marketplace server (`get_job_budget`,
`get_connects_cost`, `get_client_profile`, `get_client_spend`, `get_client_reviews`,
`get_client_job_history`, `preview_proposal`, `create_proposal_draft`, `submit_proposal`, ...)
and 10 on the portfolio server (`search_case_studies`, `search_repos`, `search_reviews`,
`search_past_proposals`, `grade_requirement`, ...). Every tool has Pydantic-constrained inputs,
an output schema and correct annotations. All writes take an idempotency key and `dry_run`.
Per-agent allowlists name exactly the tools each node uses.

**Trade-off we accept.** v1's R&D study (question A, `../gigbid/evals/results/tool_granularity.json`)
found fine-grained tools *slightly less accurate* than its best task-shaped set: on 40 tasks,
15 fine tools reached 0.975 tool-selection and argument accuracy, against 1.0 for 7 task-shaped
tools with rewritten descriptions (and 0.875 for 2 coarse tools), at about the same input
tokens (437 vs 442 per task). That was one model and 40 tasks. v2 accepts the gap because:
1. in v2 the graph's nodes call tools directly (the LLM never chooses among the 25 tools), so
   selection accuracy matters only for external hosts such as Claude Desktop;
2. each tool is trivial to describe, test, snapshot and allowlist (the risk assessor can read
   a client's spend but not their reviews);
3. a coarse tool can be added later as a composition of small ones without breaking contracts.

**Consequences.** More MCP round trips per job (about 13 marketplace and portfolio calls for a
bid). That is negligible in-process and needs watching against GigSim's rate limit in HTTP mode
(the server throttles at 20/min).
