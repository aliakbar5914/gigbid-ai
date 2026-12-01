"""Compliance guard, the human-approval gate and the idempotent submit.

These three are the safety spine of the bid graph. Compliance is routed to by the supervisor,
but `approval_gate -> submit` is a FIXED edge pair in the graph (agent/graphs/bid_graph.py):
the supervisor has no edge to `submit`, and `submit` runs only after a human `approve`."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt

from agent.config import ROOT
from agent.guards import compliance_scan, redact
from agent.handoffs import ComplianceVerdict
from agent.llm import structured
from agent.memory.promotion_rules import record_edit
from agent.mcp_client import hub
from agent.nodes.common import trace
from agent.tracing import trace_id


async def compliance(state: dict) -> dict:
    draft = dict(state["draft"])
    text = draft["cover_letter"] + "\n" + "\n".join(draft.get("screening_answers", []))
    pre = compliance_scan(text)
    if pre:  # deterministic redaction first
        draft["cover_letter"] = redact(draft["cover_letter"])
        draft["screening_answers"] = [redact(a) for a in draft.get("screening_answers", [])]
        text = draft["cover_letter"] + "\n" + "\n".join(draft["screening_answers"])
    unsupported = [c["claim"] for c in (state.get("verification") or {}).get("checks", [])
                   if c["verdict"] == "unsupported" and c["claim"] in text]
    verdict, usage = await structured(
        "compliance", "compliance",
        {"policy": (ROOT / "data/policy_pack/marketplace_policy.md").read_text(encoding="utf-8"),
         "precheck": compliance_scan(text), "unsupported": unsupported, "text": text},
        ComplianceVerdict, ctx={"precheck": compliance_scan(text), "text": text})
    if not verdict.allowed and verdict.redacted_text:
        draft["cover_letter"] = verdict.redacted_text
        text = verdict.redacted_text
    remaining = compliance_scan(text)
    allowed = not remaining and len(draft["cover_letter"]) >= 200 and (
        verdict.allowed or bool(verdict.redacted_text))
    final = ComplianceVerdict(allowed=allowed, violations=pre + verdict.violations + remaining,
                              redacted_text=draft["cover_letter"] if pre else None)
    return {"draft": draft, "compliance": final.model_dump(), "usage": usage, "steps": 1,
            "compliance_rev": state["draft_rev"],
            "status": "running" if allowed else "blocked",
            "trace": trace("compliance", allowed=allowed, violations=final.violations)}


def _payload(state: dict) -> dict:
    draft, price = state["draft"], state["price"]
    return {"job_id": state["job"]["job_id"], "cover_letter": draft["cover_letter"],
            "bid_type": price["type"], "bid_amount": price["amount"],
            "screening_answers": draft.get("screening_answers", [])}


def idempotency_key(thread_id: str, payload: dict) -> str:
    h = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]
    return f"{thread_id}:{h}"


async def approval_gate(state: dict, config: RunnableConfig) -> dict:
    """R4/C5: saves a marketplace draft (spends nothing), then interrupt() and wait for the
    human. Resume value: {"action": "approve" | "edit" | "reject", "text"?, "reason"?}."""
    thread_id = config["configurable"]["thread_id"]
    payload = _payload(state)
    preview = await hub().call("approval_gate", "create_proposal_draft",
                               {**payload, "idempotency_key": idempotency_key(thread_id, payload),
                                "trace_id": trace_id() or thread_id})
    decision = interrupt({
        "kind": "proposal_approval", "thread_id": thread_id, "draft": state["draft"],
        "evidence": {k: {"title": v["title"], "snippet": v["snippet"][:300]}
                     for k, v in state.get("evidence", {}).items()},
        "claims": state["draft"].get("claims", []), "verification": state.get("verification"),
        "risk": state["risk"], "client_brief": state.get("client_brief"),
        "price": state["price"], "critiques": state.get("critiques", []),
        "compliance": state.get("compliance"), "dry_run_preview": preview["preview"],
        "route_reason": (state.get("route") or {}).get("reason")})
    action = decision.get("action")
    upd: dict[str, Any] = {"approval": decision, "preview": preview, "steps": 1,
                           "trace": trace("approval_gate", action=action)}
    if action == "edit":  # human text: re-checked by compliance, then re-approved
        before = state["draft"]["cover_letter"]
        rev = state["draft_rev"] + 1
        upd.update({"draft": {**state["draft"], "cover_letter": decision["text"]},
                    "draft_rev": rev, "verified_rev": rev, "critiqued_rev": rev})
        upd["trace"][0]["promoted"] = record_edit(state.get("user_id", "demo"), thread_id,
                                                  before, decision["text"])
    elif action == "reject":
        upd["status"] = "rejected"
        upd["trace"][0]["reason"] = decision.get("reason", "")
    elif action != "approve":
        upd["status"] = "needs_attention"
    return upd


async def submit(state: dict, config: RunnableConfig) -> dict:
    """Reachable only from approval_gate after `approve`. The idempotency key (thread id +
    payload hash) makes a crash-and-resume re-run of this node a replay, not a second
    submission, and Connects are spent once."""
    thread_id = config["configurable"]["thread_id"]
    payload = _payload(state)
    res = await hub().call("submitter", "submit_proposal",
                           {**payload, "idempotency_key": idempotency_key(thread_id, payload),
                            "trace_id": trace_id() or thread_id})
    return {"submission": res, "status": "submitted", "steps": 1,
            "trace": trace("submit", proposal_id=res.get("proposal_id"),
                           replay=res.get("idempotent_replay"))}
