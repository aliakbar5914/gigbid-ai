"""Single entry point for every LLM call (same pattern as v1).

* Prompts come from agent/prompts/<name>.md (no inline prompts); first line `version: x`.
* Model per node comes from config (route by node), never from code.
* Backend `fake` (default) returns deterministic, schema-valid outputs (agent/fake_llm.py): the
  graph, tests, CI and the retrieval eval cost 0 paid calls.
* Backend `open` calls an OpenAI-compatible endpoint serving an open-weight model (Ollama, vLLM,
  Groq...). It is wired but NOT exercised in this scaffold. Every real call is cached in sqlite,
  counted against a hard cap (llm.max_calls -> BudgetExceeded) and appended to a ledger.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import hashlib
import json
import os
import sqlite3
import threading
import time
from typing import Any, TypeVar

from pydantic import BaseModel

from agent.config import ROOT, cfg, fallback_model, model_for

T = TypeVar("T", bound=BaseModel)
PROMPTS = ROOT / "agent/prompts"
LEDGER = ROOT / "evals/results/llm_ledger.jsonl"
_lock = threading.Lock()
_calls = 0


class BudgetExceeded(RuntimeError):
    pass


def backend() -> str:
    return os.getenv("GIGBID_LLM", cfg("llm", "backend", default="fake"))


def load_prompt(name: str) -> tuple[str, str, str]:
    """(version, system, user_template). Format: `version: x` line, system text, a line
    `---user---`, then the user template with {{var}} slots."""
    raw = (PROMPTS / f"{name}.md").read_text(encoding="utf-8")
    first, _, rest = raw.partition("\n")
    version = first.split(":", 1)[1].strip() if first.startswith("version:") else "0"
    system, _, user = rest.partition("---user---")
    return version, system.strip(), user.strip()


def render(template: str, variables: dict[str, Any]) -> str:
    out = template
    for k, v in variables.items():
        if not isinstance(v, str):
            v = json.dumps(v, ensure_ascii=False, indent=1, default=str)
        out = out.replace("{{" + k + "}}", v)
    return out


def _cache() -> sqlite3.Connection:
    path = ROOT / cfg("llm", "cache")
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, check_same_thread=False)
    con.execute("create table if not exists c (k text primary key, v text)")
    return con


GROQ_URL = "https://api.groq.com/openai/v1"


def open_api_key() -> str:
    """OPEN_LLM_API_KEY, or GROQ_API_KEY as a shortcut (both only ever read from .env)."""
    return os.getenv("OPEN_LLM_API_KEY") or os.getenv("GROQ_API_KEY") or "none"


def open_base_url() -> str:
    url = os.getenv("OPEN_LLM_BASE_URL")
    if url:
        return url
    if os.getenv("GROQ_API_KEY"):
        return GROQ_URL
    raise RuntimeError("Set OPEN_LLM_BASE_URL (or GROQ_API_KEY) in .env for the open backend")


def est_tokens(text: str) -> int:
    """Rough token estimate (about 4 characters per token for English)."""
    return max(1, len(text) // 4)


def cost_usd(model: str, tokens_in: int, tokens_out: int) -> float:
    """USD from config `models.pricing_usd_per_mtok: {model: {in: x, out: y}}` (0 if unknown:
    local models cost hardware time, reported separately as tokens per second)."""
    price = (cfg("models", "pricing_usd_per_mtok") or {}).get(model) or {}
    return round((tokens_in * price.get("in", 0) + tokens_out * price.get("out", 0)) / 1e6, 6)


def calls_made() -> int:
    return _calls


async def structured(node: str, prompt: str, variables: dict[str, Any], schema: type[T],
                     ctx: dict[str, Any] | None = None) -> tuple[T, dict]:
    """Call the model routed to `node` with prompt file `prompt`; return (parsed, usage)."""
    version, system_t, user_t = load_prompt(prompt)  # always loaded: missing prompt fails fast
    system, user = render(system_t, variables), render(user_t, variables)
    model = model_for(node)
    t0 = time.perf_counter()
    if backend() == "fake":
        from agent.fake_llm import fake_response
        obj = fake_response(schema, {**variables, **(ctx or {})})
        # Token counts are ESTIMATES (chars / 4) of the prompt a real model would get, so step and
        # token budgets behave the same way they would in production. Cost stays $0.
        return obj, {node: {"calls": 1, "in": est_tokens(system + user),
                            "out": est_tokens(obj.model_dump_json()), "cost": 0.0,
                            "secs": time.perf_counter() - t0}}

    key = hashlib.sha256(f"{model}|{prompt}@{version}|{schema.__name__}|{system}|{user}"
                         .encode()).hexdigest()
    con = _cache()
    row = con.execute("select v from c where k=?", (key,)).fetchone()
    if row:
        return schema.model_validate(json.loads(row[0])), {
            node: {"calls": 0, "in": 0, "out": 0, "cost": 0.0, "secs": 0.0}}
    obj, tin, tout, used = await _call_open(node, model, system, user, schema)
    secs = time.perf_counter() - t0
    with _lock:
        con.execute("insert or replace into c values (?,?)",
                    (key, json.dumps(obj.model_dump(mode="json"))))
        con.commit()
        LEDGER.parent.mkdir(parents=True, exist_ok=True)
        with LEDGER.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": time.time(), "node": node, "model": used,
                                "prompt": f"{prompt}@{version}", "in": tin, "out": tout,
                                "secs": round(secs, 2)}) + "\n")
    return obj, {node: {"calls": 1, "in": tin, "out": tout, "cost": cost_usd(used, tin, tout),
                        "secs": secs}}


def structured_sync(node: str, prompt: str, variables: dict[str, Any], schema: type[T],
                    ctx: dict[str, Any] | None = None) -> tuple[T, dict]:
    """Sync wrapper for code that runs in worker threads (retrieval variants such as HyDE).
    Always runs the coroutine on a fresh loop in a helper thread, so it is safe both inside and
    outside a running event loop."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
        return ex.submit(asyncio.run, structured(node, prompt, variables, schema, ctx)).result()


async def _call_open(node: str, model: str, system: str, user: str, schema: type[T]):
    """OpenAI-compatible call to an open-weight model. Requires `pip install .[live]` and
    OPEN_LLM_BASE_URL / OPEN_LLM_API_KEY. Not exercised in the scaffold."""
    global _calls
    from langchain_openai import ChatOpenAI  # optional dependency (extra `live`)

    models = [model] + ([fallback_model()] if fallback_model() not in (None, model) else [])
    last: Exception | None = None
    for m in models:
        for attempt in range(cfg("llm", "retries", default=2) + 1):
            with _lock:
                if _calls >= int(os.getenv("GIGBID_MAX_CALLS", cfg("llm", "max_calls"))):
                    raise BudgetExceeded(f"LLM call cap reached ({_calls})")
                _calls += 1
            try:
                llm = ChatOpenAI(model=m, base_url=open_base_url(), api_key=open_api_key(),
                                 timeout=cfg("llm", "timeout_s", default=60), max_retries=0)
                res = await llm.with_structured_output(schema, include_raw=True).ainvoke(
                    [("system", system), ("user", user)])
                if res.get("parsed") is None:
                    raise ValueError(f"parse error: {res.get('parsing_error')}")
                um = getattr(res["raw"], "usage_metadata", None) or {}
                return res["parsed"], um.get("input_tokens", 0), um.get("output_tokens", 0), m
            except BudgetExceeded:
                raise
            except Exception as e:  # rate limit / 5xx / parse: bounded retry with backoff
                last = e
                await asyncio.sleep(min(2 ** attempt * 2, 20))
    raise RuntimeError(f"LLM call failed for node={node}: {last}")


def usage_totals(usage: dict) -> dict:
    tot = {"calls": 0, "in": 0, "out": 0, "cost": 0.0, "secs": 0.0}
    for u in (usage or {}).values():
        for k in tot:
            tot[k] += u.get(k, 0)
    return tot
