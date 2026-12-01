"""GitHub repo ingestion through GitHub's OFFICIAL MCP server (A5, B1): a third-party server we
did not write. Read-only: we only call `get_file_contents`. No scraping of github.com pages.

    python -m rag.ingest.github --persona ml_engineer owner/repo [owner/repo2 ...]

Needs GITHUB_TOKEN in .env (a fine-grained token with read-only "Contents" access is enough).
Each repo becomes an evidence item: README + up to MAX_FILES top-level code files, written to
data/personas/<persona>/repos/<id>/ and added to repos/index.json; then the index is updated
incrementally (only new chunks are embedded)."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
from typing import Any

from agent.config import ROOT

GITHUB_MCP_URL = os.getenv("GITHUB_MCP_URL", "https://api.githubcopilot.com/mcp/")
CODE_EXT = (".py", ".ts", ".js", ".sql", ".ipynb", ".go", ".rs")
MAX_FILES = 3
MAX_CHARS = 12000


def _text(result: Any) -> str:
    """MCP tool results come back as text and/or embedded resources; join whatever is there."""
    parts = []
    for c in getattr(result, "content", None) or []:
        if getattr(c, "text", None):
            parts.append(c.text)
        res = getattr(c, "resource", None)
        if res is not None and getattr(res, "text", None):
            parts.append(res.text)
    return "\n".join(parts)


def _listing(text: str) -> list[str]:
    """A directory listing comes back as JSON (list of {name, type, path})."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return []
    items = data if isinstance(data, list) else data.get("entries", [])
    return [i.get("path") or i.get("name") for i in items if i.get("type") == "file"]


async def fetch_repo(session, owner: str, repo: str) -> dict:
    async def get(path: str) -> str:
        res = await session.call_tool("get_file_contents",
                                      {"owner": owner, "repo": repo, "path": path})
        return "" if res.isError else _text(res)

    readme = await get("README.md")
    files = [p for p in _listing(await get("/")) if p.endswith(CODE_EXT)][:MAX_FILES]
    code = {p: (await get(p))[:MAX_CHARS] for p in files}
    return {"owner": owner, "repo": repo, "readme": readme[:MAX_CHARS], "code": code}


def write_repo(persona: str, data: dict) -> str:
    base = ROOT / "data/personas" / persona / "repos"
    rid = "gh-" + re.sub(r"[^\w-]", "-", f"{data['owner']}-{data['repo']}").lower()[:36]
    folder = base / rid
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "README.md").write_text(data["readme"] or f"# {data['repo']}\n", encoding="utf-8")
    for path, text in data["code"].items():
        (folder / os.path.basename(path)).write_text(text, encoding="utf-8")
    idx_path = base / "index.json"
    index = json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.exists() else []
    index = [r for r in index if r["id"] != rid] + [{
        "id": rid, "name": data["repo"], "description": f"GitHub {data['owner']}/{data['repo']}",
        "skills": [], "date": "", "related_case_study": None, "source": "github_mcp"}]
    idx_path.write_text(json.dumps(index, indent=1), encoding="utf-8")
    return rid


async def ingest(persona: str, repos: list[str]) -> dict:
    token = os.getenv("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GITHUB_TOKEN is not set in .env")
    from langchain_mcp_adapters.client import MultiServerMCPClient

    from rag.index.indexes import reindex
    client = MultiServerMCPClient({"github": {
        "transport": "streamable_http", "url": GITHUB_MCP_URL,
        "headers": {"Authorization": f"Bearer {token}"}}})
    added = []
    async with client.session("github") as s:
        for full in repos:
            owner, repo = full.split("/", 1)
            added.append(write_repo(persona, await fetch_repo(s, owner, repo)))
    return {"added": added, **reindex(persona)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--persona", required=True)
    ap.add_argument("repos", nargs="+", help="owner/repo")
    a = ap.parse_args()
    print(asyncio.run(ingest(a.persona, a.repos)))


if __name__ == "__main__":
    main()
