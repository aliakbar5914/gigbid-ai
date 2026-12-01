"""Schema snapshot: fails when a tool signature changes unintentionally.
Regenerate deliberately with UPDATE_SNAPSHOTS=1."""
import json
import os
from pathlib import Path

import pytest
from mcp.shared.memory import create_connected_server_and_client_session as mem

SNAP = Path(__file__).parent / "snapshots"


async def _tools(server):
    mod = __import__(f"mcp_servers.{server}.server", fromlist=["mcp"])
    async with mem(mod.mcp._mcp_server) as s:
        return {t.name: t for t in (await s.list_tools()).tools}


@pytest.mark.parametrize("server", ["portfolio", "marketplace", "workspace"])
async def test_tool_schema_snapshot(server):
    tools = await _tools(server)
    current = {n: {"input": t.inputSchema, "output": t.outputSchema,
                   "annotations": t.annotations.model_dump() if t.annotations else None}
               for n, t in sorted(tools.items())}
    path = SNAP / f"{server}.json"
    SNAP.mkdir(exist_ok=True)
    if os.getenv("UPDATE_SNAPSHOTS") or not path.exists():
        path.write_text(json.dumps(current, indent=1, sort_keys=True))
    assert current == json.loads(path.read_text()), f"{server} tool schema changed"


async def test_fine_grained_write_tools_annotated_and_idempotent():
    tools = await _tools("marketplace")
    assert len(tools) >= 15  # v2: many small tools
    for name in ("create_proposal_draft", "submit_proposal", "send_message"):
        a, schema = tools[name].annotations, tools[name].inputSchema
        assert a.readOnlyHint is False and a.idempotentHint is True
        assert "idempotency_key" in schema["required"] and "dry_run" in schema["properties"]
        assert tools[name].outputSchema
    assert tools["submit_proposal"].annotations.destructiveHint is True
    for name in ("get_job_budget", "get_client_spend", "get_client_reviews", "preview_proposal"):
        assert tools[name].annotations.readOnlyHint is True
