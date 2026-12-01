"""X4 Client research (signature extension, scaffold). Builds a ClientBrief from the client's
marketplace history using four small official-API tools (profile, spend, reviews, past jobs).
No scraping, no web search, no attempt to identify the person behind the account. Planned
extension: public company information through an official search API (docs/EXTENSION.md)."""
from __future__ import annotations

from agent.guards import wrap_untrusted
from agent.handoffs import ClientBrief
from agent.llm import structured
from agent.mcp_client import hub
from agent.nodes.common import trace

TOOLS = ["get_client_profile", "get_client_spend", "get_client_reviews",
         "get_client_job_history"]


async def client_research(state: dict) -> dict:
    cid = state["job"].get("client_id")
    if not cid:
        return {"client_brief": ClientBrief(summary="unknown client").model_dump(), "steps": 1,
                "trace": trace("client_research", skipped="no client id")}
    client: dict = {"client_id": cid}
    for tool in TOOLS:
        res = await hub().call("client_research", tool, {"client_id": cid})
        client.update({k: v for k, v in res.items() if k not in {"reviews", "jobs"}})
        if tool == "get_client_reviews":
            client["freelancer_reviews"] = res["reviews"]
        if tool == "get_client_job_history":
            client["job_history"] = res["jobs"]
    shown = {**client, "freelancer_reviews": [wrap_untrusted(r, "REVIEW")
                                              for r in client.get("freelancer_reviews", [])]}
    brief, usage = await structured("client_research", "client_research",
                                    {"client": shown, "sources": TOOLS,
                                     "job_title": state["job"]["title"]},
                                    ClientBrief, ctx={"client": client, "sources": TOOLS})
    brief = brief.model_copy(update={"client_id": cid, "sources": TOOLS})
    return {"client_brief": brief.model_dump(), "usage": usage, "steps": 1,
            "trace": trace("client_research", tier=brief.spend_tier, flags=brief.red_flags,
                           tools=TOOLS)}
