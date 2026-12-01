"""Shared helpers: zero-LLM requirement decomposition, reciprocal rank fusion, chunk -> item
collapse."""
from __future__ import annotations

import html
import re

from agent.config import cfg
from rag.index.indexes import Index

# Phrases that usually carry a capability in a web-dev job post.
SKILL_HINT = re.compile(
    r"\b(react|next|node|express|nest|django|drf|fastapi|flask|python|typescript|javascript|"
    r"postgres|mysql|mongo|sql|database|stripe|payment|checkout|subscription|paypal|shopify|"
    r"app|api|rest|graphql|endpoint|auth|login|test|unit|aws|lambda|fargate|terraform|docker|"
    r"deploy|ci/cd|front[- ]?end|back[- ]?end|full[- ]?stack|ui|component|figma|responsive|"
    r"tailwind|css|vue|svelte|three|webgl|chart|diagram|dashboard|excel|import|script|index|"
    r"search|performance|optimi|integrat|webhook|email|notification|download|marketplace|"
    r"booking|flutter|ios|android|wordpress|php|laravel|seo|marketing|ads|design|3d|animation|"
    r"chatbot|gpt|llm|pinecone|inference|model)\w*", re.I)


def clean_text(job: dict) -> str:
    return html.unescape(f"{job.get('title', '')}. {job.get('description', '')}")


def heuristic_requirements(job: dict, max_n: int | None = None) -> list[str]:
    """Split a post into short capability phrases (bullets / sentences that name a skill).
    Used by the fake LLM, the Fit Matcher (which runs before the Analyst finishes) and the
    offline retrieval eval, so retrieval numbers never depend on a model."""
    max_n = max_n or cfg("retrieval", "max_requirements", default=5)
    parts = re.split(r"(?<=[.!?;:])\s+|\n+|\s[-•*]\s|\s\d\)\s", clean_text(job))
    reqs = [p.strip(" -•*") for p in parts if SKILL_HINT.search(p) and 3 <= len(p.split()) <= 40]
    out, seen = [], set()
    for r in reqs:
        key = r.lower()[:60]
        if key not in seen:
            seen.add(key)
            out.append(r)
    skills = [s for s in job.get("skills") or [] if SKILL_HINT.search(s)]
    if skills and len(out) < max_n:
        out.append("Skills: " + ", ".join(skills[:6]))
    return out[:max_n] or [job.get("title", "")]


def rrf(rankings: list[list[int]], k: int = 60) -> list[tuple[int, float]]:
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, cid in enumerate(ranking):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank + 1)
    return sorted(scores.items(), key=lambda x: -x[1])


def to_items(index: Index, scored_chunks: list[tuple[int, float]], k: int) -> list[dict]:
    """Collapse chunk hits to evidence items (max score per item), best first."""
    best: dict[str, float] = {}
    snippet: dict[str, str] = {}
    for cid, s in scored_chunks:
        iid = index.chunks[cid]["item_id"]
        if iid not in best or s > best[iid]:
            best[iid] = s
            snippet[iid] = index.chunks[cid]["text"][:400]
    out = []
    for iid, s in sorted(best.items(), key=lambda x: -x[1])[:k]:
        it = index.items[iid]
        out.append({"id": iid, "type": it["type"], "title": it["title"], "score": round(s, 4),
                    "snippet": snippet[iid], "date": it.get("date"),
                    "client_industry": it.get("client_industry"), "skills": it.get("skills", []),
                    "source": f"portfolio://{it['type']}/{iid}"})
    return out


def job_query(job: dict) -> str:
    return clean_text(job)[:2000]


def hybrid_ranking(index: Index, queries: list[str], per_query: int = 20
                   ) -> list[tuple[int, float]]:
    rankings = []
    for q in queries:
        rankings.append([cid for cid, _ in index.dense(q, per_query)])
        rankings.append([cid for cid, _ in index.sparse(q, per_query)])
    return rrf(rankings)
