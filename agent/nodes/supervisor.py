"""Supervisor / router (v2's graph shape). After the parallel analysts, control always returns
here and the supervisor decides which worker runs next from the current state, instead of a
fixed pricing -> writer -> critic -> compliance chain.

The router is deliberately a deterministic policy over typed state, not an LLM: the job post is
untrusted text, and a routing LLM that read it could be talked into skipping a check. Two
things are outside the router's reach by construction (agent/graphs/bid_graph.py):
  * it can route TO `approval_gate` but has no edge to `submit`;
  * `submit` is reachable only from `approval_gate`, and only after a human `approve`.

Routing policy (first matching rule wins):
  budget exceeded                         -> needs_attention
  terminal status                         -> end
  no decision, borderline risk, no brief  -> client_research   (research before deciding)
  no decision                             -> decide here (bid / watch / skip); skip|watch -> end
  bid, client has history, no brief       -> client_research
  bid, no price                           -> pricing
  no draft, or critic sent the draft back -> writer
  draft not verified                      -> verifier
  draft not critiqued                     -> critic
  draft not compliance-checked            -> compliance
  otherwise                               -> approval_gate
"""
from __future__ import annotations

from agent.config import cfg
from agent.handoffs import BidDecision, FitReport, RiskReport, RouteDecision
from agent.nodes.common import over_budget, trace

TERMINAL = {"skipped", "watching", "blocked", "rejected", "submitted", "needs_attention",
            "degraded_queued", "dead_letter"}


def decide(state: dict) -> BidDecision:
    th = cfg("thresholds")
    risk, fit = RiskReport(**state["risk"]), FitReport(**state["fit"])
    brief = state.get("client_brief") or {}
    reasons = []
    if risk.is_scam or risk.score > th["max_risk"]:
        action = "skip"
        reasons.append(f"risk {risk.score:.2f} flags={risk.flags}")
    elif fit.score < th["watch_min_fit"]:
        action = "skip"
        reasons.append(f"fit {fit.score:.2f} below {th['watch_min_fit']}")
    elif fit.score < th["bid_min_fit"] or risk.client_quality < th["min_client_quality_for_bid"]:
        action = "watch"
        reasons.append(f"fit {fit.score:.2f} / client quality {risk.client_quality:.2f}")
    else:
        action = "bid"
        reasons.append(f"fit {fit.score:.2f}, risk {risk.score:.2f}")
    if brief.get("red_flags"):
        reasons.append(f"client brief red flags: {brief['red_flags']}")
    if risk.injection_detected:
        reasons.append("job post contains instructions aimed at AI; ignored")
    return BidDecision(action=action, reasons=reasons)


def route(state: dict) -> tuple[RouteDecision, dict]:
    """Pure routing policy: returns the decision plus any state updates (e.g. the bid decision)."""
    upd: dict = {}
    if over_budget(state):
        return RouteDecision(next="needs_attention", reason="step or token budget exceeded"), upd
    if state.get("status") in TERMINAL:
        return RouteDecision(next="end", reason=f"status {state['status']}"), upd
    client_known = bool((state.get("client") or {}).get("client_id"))
    has_brief = "client_brief" in state
    if not state.get("decision"):
        borderline = state["risk"]["score"] >= cfg("thresholds", "max_risk") / 2
        if borderline and client_known and not has_brief and not state["risk"].get("is_scam"):
            return RouteDecision(next="client_research",
                                 reason="borderline risk: research the client before deciding"), upd
        d = decide(state)
        upd["decision"] = d.model_dump()
        if d.action != "bid":
            upd["status"] = {"skip": "skipped", "watch": "watching"}[d.action]
            return RouteDecision(next="end", reason=f"decision {d.action}: {d.reasons[0]}"), upd
    if client_known and not has_brief:
        return RouteDecision(next="client_research", reason="bid: build the client brief"), upd
    if not state.get("price"):
        return RouteDecision(next="pricing", reason="bid: no price yet"), upd
    rev = state.get("draft_rev", 0)
    crit = state.get("critiques") or []
    if not state.get("draft") or (crit and crit[-1].get("send_back")
                                  and state.get("critiqued_rev") == rev):
        why = "critic sent the draft back" if state.get("draft") else "no draft yet"
        return RouteDecision(next="writer", reason=why), upd
    if state.get("verified_rev") != rev:
        return RouteDecision(next="verifier", reason=f"draft r{rev} not claim-checked"), upd
    if state.get("critiqued_rev") != rev:
        return RouteDecision(next="critic", reason=f"draft r{rev} not critiqued"), upd
    if state.get("compliance_rev") != rev:
        return RouteDecision(next="compliance", reason=f"draft r{rev} not compliance-checked"), upd
    return RouteDecision(next="approval_gate", reason="all checks passed: ask the human"), upd


def supervisor(state: dict) -> dict:
    decision, upd = route(state)
    if decision.next == "approval_gate":
        upd["status"] = "awaiting_approval"
    return {**upd, "route": decision.model_dump(), "steps": 1,
            "trace": trace("supervisor", next=decision.next, reason=decision.reason)}


def needs_attention(state: dict) -> dict:
    return {"status": "needs_attention", "steps": 1,
            "trace": trace("needs_attention", steps=state.get("steps"))}
