"""App database: users, settings, encrypted OAuth tokens and the job/run index the UI lists.

Postgres when DATABASE_URL is set (compose / deployment), otherwise SQLite at
data/processed/app.sqlite. SQL is written once with `?` placeholders; for Postgres they are
converted to `%s`. Every query that reads user data filters by user_id (tenant scoping, E4).
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from typing import Any

from agent.config import ROOT

SCHEMA = [
    """create table if not exists users (
        id text primary key, email text unique not null, pw_hash text not null,
        persona text not null, settings text not null, created real not null)""",
    """create table if not exists oauth_tokens (
        user_id text not null, provider text not null, kind text not null,
        ciphertext text not null, updated real not null,
        primary key (user_id, provider, kind))""",
    """create table if not exists runs (
        thread_id text primary key, user_id text not null, kind text not null,
        job_id text, title text, status text, fit real, risk real, action text,
        price text, connects integer, category text, flags text, trace_id text,
        latency_s real, tokens integer, cost_usd real, updated real not null)""",
    """create table if not exists rejections (
        id integer primary key {autoinc}, user_id text not null, thread_id text not null,
        reason text, created real not null)""",
]

_lock = threading.Lock()
_conn: Any = None


def _is_pg() -> bool:
    return bool(os.getenv("DATABASE_URL"))


def connect():
    global _conn
    if _conn is not None:
        return _conn
    if _is_pg():
        import psycopg
        from psycopg.rows import dict_row
        _conn = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True, row_factory=dict_row)
        autoinc = "generated always as identity"
    else:
        path = os.getenv("GIGBID_APP_DB", str(ROOT / "data/processed/app.sqlite"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        _conn.row_factory = sqlite3.Row
        autoinc = "autoincrement"
    for stmt in SCHEMA:
        _conn.execute(stmt.replace("{autoinc}", autoinc)
                      .replace("integer primary key generated", "integer primary key generated"))
    return _conn


def reset_for_tests():
    global _conn
    _conn = None


def q(sql: str, params: tuple = ()) -> list[dict]:
    """Run one statement; return rows as dicts (empty list for writes)."""
    con = connect()
    if _is_pg():
        sql = sql.replace("?", "%s")
    with _lock:
        cur = con.execute(sql, params)
        try:
            rows = cur.fetchall()
        except Exception:  # statements without a result set
            return []
    return [dict(r) for r in rows]


def one(sql: str, params: tuple = ()) -> dict | None:
    rows = q(sql, params)
    return rows[0] if rows else None


# ---------------- run index (what the inbox / pipeline / analytics list) ----------------
RUN_FIELDS = ("kind", "job_id", "title", "status", "fit", "risk", "action", "price", "connects",
              "category", "flags", "trace_id", "latency_s", "tokens", "cost_usd")


def upsert_run(thread_id: str, user_id: str, **fields):
    fields = {k: (json.dumps(v) if k == "flags" and not isinstance(v, str) else v)
              for k, v in fields.items() if k in RUN_FIELDS and v is not None}
    existing = one("select thread_id from runs where thread_id=? and user_id=?",
                   (thread_id, user_id))
    if existing:
        if fields:
            sets = ", ".join(f"{k}=?" for k in fields)
            q(f"update runs set {sets}, updated=? where thread_id=? and user_id=?",
              (*fields.values(), time.time(), thread_id, user_id))
    else:
        cols = ["thread_id", "user_id", *fields, "updated"]
        q(f"insert into runs ({', '.join(cols)}) values ({', '.join('?' * len(cols))})",
          (thread_id, user_id, *fields.values(), time.time()))


def list_runs(user_id: str, kind: str | None = None) -> list[dict]:
    rows = q("select * from runs where user_id=? order by updated desc", (user_id,))
    out = [r for r in rows if kind is None or r["kind"] == kind]
    for r in out:
        r["flags"] = json.loads(r["flags"]) if r.get("flags") else []
    return out
