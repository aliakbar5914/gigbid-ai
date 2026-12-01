# ADR 0005: Supervisor/router after the parallel analysts

**Status:** accepted. **Differs from v1** (a fixed pricing → writer → verifier → critic →
compliance chain).

**Decision.** After the required parallel fan-out (Send to analyst, risk assessor and fit
matcher), every worker returns to a `supervisor` node that picks the next worker from state.
It uses revision counters (`draft_rev` vs `verified_rev` / `critiqued_rev` / `compliance_rev`)
to know what is stale. The router is a **deterministic policy**, not an LLM: the job post is
untrusted, and a routing LLM that reads it could be talked out of a check.

**What the router cannot do.** `RouteDecision.next` has no `submit` value, and the graph has no
supervisor→submit edge. `submit` is reachable only from `approval_gate` after a human
`approve`. The critic loop is bounded at 2 (`budgets.max_revisions`), and the step/token
budgets route to `needs_attention`. All of this is tested in `tests/unit/test_supervisor.py`.

**Consequences.** New behaviour costs a rule rather than rewiring: research-before-deciding on
borderline risk, and edits re-checked by compliance only. Each hop costs one extra supervisor
step (budget raised to 24). The assignment's R&D question C mentions the prebuilt
`langgraph-supervisor`; ours is hand-written because the assignment requires a hand-written
StateGraph.
