"""Bid graph (C1), v2 shape: parallel analysts -> SUPERVISOR that routes to workers -> fixed
human gate -> fixed submit. One thread per job.

           ┌─ analyst ───────┐
 START ─Send┼─ risk_assessor ─┼─> supervisor <──────────────────────────────┐
           └─ fit_matcher ───┘      │ routes on state (agent/nodes/supervisor.py)
                                    ├─> client_research ─┐                  │
                                    ├─> pricing ─────────┤                  │
                                    ├─> writer ──────────┤  every worker    │
                                    ├─> verifier ────────┤  returns to the  │
                                    ├─> critic ──────────┤  supervisor ─────┘
                                    ├─> compliance ──────┘
                                    ├─> needs_attention ─> END
                                    ├─> END (skip / watch / blocked / rejected)
                                    └─> approval_gate [interrupt()]
                                            ├─ approve ─> submit (idempotency key) ─> END
                                            ├─ edit ────> supervisor (-> compliance -> gate)
                                            └─ reject ──> END

The supervisor can reach approval_gate but there is NO edge from the supervisor (or any
worker) to `submit`; `submit` is only reachable through approval_gate's `approve` branch.
Failure states: degraded_queued (marketplace down), needs_attention (step/token budget),
dead_letter (unrecoverable node error), blocked (compliance)."""
from __future__ import annotations

import functools
import inspect
import traceback

from langgraph.errors import GraphBubbleUp
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from agent.llm import BudgetExceeded
from agent.marketplace_port import MarketplaceUnavailable
from agent.nodes import analysis, client_research, gate, pricing, supervisor, writing
from agent.nodes.common import trace
from agent.state import BidState

WORKERS = {"client_research": client_research.client_research, "pricing": pricing.pricing,
           "writer": writing.writer, "verifier": writing.verifier, "critic": writing.critic,
           "compliance": gate.compliance}
ANALYSTS = {"analyst": analysis.analyst, "risk_assessor": analysis.risk_assessor,
            "fit_matcher": analysis.fit_matcher}
HALT = {"degraded_queued", "needs_attention", "dead_letter", "blocked", "skipped", "watching"}


def safe(fn):
    """Per-node failure handling: failures become visible states instead of crashes."""
    takes_config = "config" in inspect.signature(fn).parameters

    async def run(state, config=None):
        if state.get("status") in HALT:
            return {}
        try:
            res = fn(state, config) if takes_config else fn(state)
            return await res if inspect.isawaitable(res) else res
        except GraphBubbleUp:  # interrupts must propagate
            raise
        except MarketplaceUnavailable as e:
            return {"status": "degraded_queued", "errors": [f"{fn.__name__}: {e}"],
                    "trace": trace(fn.__name__, error="marketplace unavailable")}
        except BudgetExceeded as e:
            return {"status": "needs_attention", "errors": [f"{fn.__name__}: {e}"]}
        except Exception as e:
            return {"status": "dead_letter",
                    "errors": [f"{fn.__name__}: {e!r}\n{traceback.format_exc(limit=3)}"],
                    "trace": trace(fn.__name__, error=repr(e))}

    if takes_config:
        @functools.wraps(fn)
        async def wrapped(state, config):
            return await run(state, config)
    else:
        @functools.wraps(fn)
        async def wrapped(state):
            return await run(state)
    return wrapped


def fan_out(state: BidState):
    return [Send(n, state) for n in ANALYSTS]


def route_supervisor(state: BidState) -> str:
    nxt = (state.get("route") or {}).get("next", "end")
    if state.get("status") in HALT and nxt != "needs_attention":
        return END
    return END if nxt == "end" else nxt


def route_approval(state: BidState) -> str:
    action = (state.get("approval") or {}).get("action")
    if state.get("status") in HALT | {"rejected"}:
        return END
    return {"approve": "submit", "edit": "supervisor"}.get(action, END)


def build_bid_graph(checkpointer=None, store=None):
    g = StateGraph(BidState)
    for name, fn in {**ANALYSTS, **WORKERS}.items():
        g.add_node(name, safe(fn))
    g.add_node("supervisor", safe(supervisor.supervisor))
    g.add_node("approval_gate", safe(gate.approval_gate))
    g.add_node("submit", safe(gate.submit))
    g.add_node("needs_attention", supervisor.needs_attention)

    g.add_conditional_edges(START, fan_out, list(ANALYSTS))
    for n in ANALYSTS:
        g.add_edge(n, "supervisor")
    g.add_conditional_edges("supervisor", route_supervisor,
                            [*WORKERS, "approval_gate", "needs_attention", END])
    for n in WORKERS:
        g.add_edge(n, "supervisor")
    g.add_conditional_edges("approval_gate", route_approval, ["submit", "supervisor", END])
    g.add_edge("submit", END)
    g.add_edge("needs_attention", END)
    return g.compile(checkpointer=checkpointer, store=store)
