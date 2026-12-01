"""The router decides from state, loops the critic, respects budgets, and cannot route to submit."""
import typing

from agent.handoffs import RouteDecision
from agent.nodes.supervisor import route

BASE = {"risk": {"score": 0.0, "client_quality": 0.9, "is_scam": False, "flags": [],
                 "injection_detected": False},
        "fit": {"score": 0.9, "matches": [], "missing": []},
        "client": {"client_id": "cl-001"}, "status": "running", "steps": 3}


def test_router_has_no_submit_option():
    assert "submit" not in typing.get_args(RouteDecision.model_fields["next"].annotation)


def test_routing_sequence_and_critic_loop():
    s = dict(BASE)
    r, upd = route(s)
    assert r.next == "client_research" and upd["decision"]["action"] == "bid"
    s.update(upd, client_brief={}, price={"amount": 1})
    assert route(s)[0].next == "writer"
    s.update(draft={"cover_letter": "x"}, draft_rev=1)
    assert route(s)[0].next == "verifier"
    s.update(verified_rev=1)
    assert route(s)[0].next == "critic"
    s.update(critiqued_rev=1, critiques=[{"send_back": True}])
    assert route(s)[0].next == "writer"            # critic loop
    s.update(draft_rev=2, verified_rev=2, critiqued_rev=2, critiques=[{"send_back": False}])
    assert route(s)[0].next == "compliance"
    s.update(compliance_rev=2)
    assert route(s)[0].next == "approval_gate"


def test_budget_and_skip():
    assert route({**BASE, "steps": 99})[0].next == "needs_attention"
    r, upd = route({**BASE, "fit": {"score": 0.1, "matches": [], "missing": []}})
    assert r.next == "end" and upd["status"] == "skipped"
