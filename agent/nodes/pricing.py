"""Pricing Strategist: deterministic, explainable. Bid inside the client's range, nudged toward
the persona's target, never below the floor; then decide whether the Connects are worth it.
Market statistics come from all ~64k real rows (data/processed/pricing_stats.json)."""
from __future__ import annotations

import json

from agent.config import ROOT, cfg
from agent.handoffs import PriceQuote
from agent.mcp_client import hub
from agent.nodes.common import persona_of, trace
from rag.ingest.loaders import load_profile


def _stats(category: str) -> dict:
    p = ROOT / "data/processed/pricing_stats.json"
    return json.loads(p.read_text()).get(category, {}) if p.exists() else {}


async def pricing(state: dict) -> dict:
    job, prof, pc = state["job"], load_profile(persona_of(state)), cfg("pricing")
    jid = {"job_id": job["job_id"]}
    budget = await hub().call("pricing", "get_job_budget", jid)
    cost = (await hub().call("pricing", "get_connects_cost", jid))["connects"] or \
        pc["default_connects_cost"]
    bal = (await hub().call("pricing", "get_connects_balance", {}))["connects"]
    stats = _stats(job.get("category", "other"))
    reasons = []
    if budget["type"] == "hourly":
        hi = budget["hourly_high_usd"] or budget["hourly_low_usd"] or prof["hourly_rate_target"]
        amount = max(prof["hourly_rate_floor"], min(prof["hourly_rate_target"], hi))
        typ, value = "hourly", amount * pc["assumed_hours_for_hourly"]
        below_floor = hi < prof["hourly_rate_floor"]
        why = (f"client range ${budget['hourly_low_usd']}-{hi}/h; target "
               f"${prof['hourly_rate_target']}/h; floor ${prof['hourly_rate_floor']}/h; market "
               f"median ${stats.get('hourly', {}).get('median')}/h")
    else:
        b = budget["fixed_usd"] or stats.get("fixed", {}).get("median") or \
            prof["fixed_price_floor"]
        amount = max(prof["fixed_price_floor"], b)
        typ, value = "fixed", amount
        below_floor = b < prof["fixed_price_floor"]
        why = (f"client budget ${b:g}; floor ${prof['fixed_price_floor']}; market median "
               f"${stats.get('fixed', {}).get('median')}")
    p_win = 0.05 + 0.25 * state["fit"]["score"]
    worth = (p_win * value >= pc["min_expected_value_ratio"] * cost * pc["connects_usd_value"]
             and bal >= cost and not below_floor)
    if below_floor:
        reasons.append("client budget below the persona's floor")
    if bal < cost:
        reasons.append("not enough Connects")
    q = PriceQuote(type=typ, amount=round(amount, 2), connects_cost=int(cost),
                   connects_worth_it=worth,
                   rationale=f"{why}; Connects {cost} (balance {bal}); expected value "
                             f"${p_win * value:.0f} at p(win)={p_win:.2f}")
    upd = {"price": q.model_dump(), "steps": 1,
           "trace": trace("pricing", amount=q.amount, worth=worth,
                          tools=["get_job_budget", "get_connects_cost", "get_connects_balance"])}
    if not worth:
        upd["status"] = "watching"
        upd["decision"] = {**state["decision"], "action": "watch",
                           "reasons": state["decision"]["reasons"]
                           + (reasons or ["Connects not worth it"])}
    return upd
