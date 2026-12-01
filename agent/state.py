"""Graph state (C2).

Three things are kept apart:
  * State (this module): what one job / conversation needs right now.
  * Execution trace: `trace` is the per-thread audit list (node, tool, args summary, routing
    reason); the durable copy is the MCP servers' append-only audit log.
  * Long-term memory: only promoted knowledge in the LangGraph store (agent/memory/), written by
    explicit promotion rules, never raw tool output.

v2 adds revision counters so the supervisor can tell whether the current draft has been
verified / critiqued / compliance-checked (`*_rev == draft_rev`), and the X4 `client_brief`.
Parallel branches (analyst / risk / matcher) write distinct keys; accumulators use reducers.
"""
from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


def merge_usage(a: dict | None, b: dict | None) -> dict:
    out = {k: dict(v) for k, v in (a or {}).items()}
    for node, u in (b or {}).items():
        cur = out.setdefault(node, {"calls": 0, "in": 0, "out": 0, "cost": 0.0, "secs": 0.0})
        for k in cur:
            cur[k] += u.get(k, 0)
    return out


class BidState(TypedDict, total=False):
    user_id: str
    persona: str                     # whose portfolio backs the claims
    job: dict[str, Any]              # raw job (untrusted text inside)
    client: dict[str, Any]           # client profile + spend (risk assessor)
    job_spec: dict[str, Any]         # JobSpec
    risk: dict[str, Any]             # RiskReport
    fit: dict[str, Any]              # FitReport
    evidence: dict[str, dict]        # evidence_id -> item (claimable ones only)
    client_brief: dict[str, Any]     # ClientBrief (X4)
    decision: dict[str, Any]         # BidDecision
    route: dict[str, Any]            # last RouteDecision from the supervisor
    price: dict[str, Any]            # PriceQuote
    draft: dict[str, Any]            # ProposalDraft (latest)
    draft_rev: int                   # increments on every new draft or human edit
    verified_rev: int
    critiqued_rev: int
    compliance_rev: int
    verification: dict[str, Any]     # ClaimVerification of the latest draft
    unsupported_before: int
    critiques: Annotated[list[dict], operator.add]
    revisions: int                   # critic send-backs used (max budgets.max_revisions)
    compliance: dict[str, Any]       # ComplianceVerdict
    preview: dict[str, Any]          # draft / dry-run preview from the marketplace
    approval: dict[str, Any]         # {action: approve|edit|reject, text?, reason?}
    submission: dict[str, Any]
    status: str                      # running|skipped|watching|awaiting_approval|submitted|
                                     # rejected|blocked|needs_attention|degraded_queued|dead_letter
    steps: Annotated[int, operator.add]
    usage: Annotated[dict, merge_usage]
    trace: Annotated[list[dict], operator.add]
    errors: Annotated[list[str], operator.add]


class ConversationState(TypedDict, total=False):
    user_id: str
    persona: str
    thread: dict[str, Any]
    reply: dict[str, Any]
    slots: list[dict]
    compliance: dict[str, Any]
    approval: dict[str, Any]
    sent: dict[str, Any]
    status: str
    steps: Annotated[int, operator.add]
    usage: Annotated[dict, merge_usage]
    trace: Annotated[list[dict], operator.add]
    errors: Annotated[list[str], operator.add]
