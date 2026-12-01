"""Users and sessions: scrypt password hashes (stdlib) and a signed JWT in an httpOnly cookie.

Why a cookie and not a bearer header? The browser's EventSource (used for live run streaming)
cannot send custom headers, but it does send cookies. httpOnly keeps the token away from
JavaScript; SameSite=Lax blocks cross-site form posts.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import uuid

import jwt
from fastapi import Cookie, HTTPException

from apps.api import db

COOKIE = "gigbid_session"
SESSION_HOURS = 12
DEFAULT_SETTINGS = {
    "hourly_rate_floor": None, "hourly_rate_target": None, "weekly_connects_budget": 60,
    "autonomy": "suggest",            # suggest | auto_skip_low_fit  (never auto-send)
    "saved_searches": [], "marketplace": "gigsim", "min_fit": 0.3,
}


def _secret() -> str:
    key = os.getenv("GIGBID_SECRET_KEY")
    if key:
        return key
    if os.getenv("APP_ENV", "development") == "production":
        raise RuntimeError("GIGBID_SECRET_KEY must be set in production")
    return "dev-only-not-secret"  # local development only


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)
    return base64.b64encode(salt + dk).decode()


def check_password(password: str, stored: str) -> bool:
    raw = base64.b64decode(stored)
    salt, dk = raw[:16], raw[16:]
    test = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)
    return hmac.compare_digest(dk, test)


def create_user(email: str, password: str, persona: str, settings: dict | None = None) -> dict:
    email = email.strip().lower()
    if db.one("select id from users where email=?", (email,)):
        raise HTTPException(409, "email already registered")
    uid = "u_" + uuid.uuid4().hex[:10]
    db.q("insert into users (id, email, pw_hash, persona, settings, created) values (?,?,?,?,?,?)",
         (uid, email, hash_password(password), persona,
          json.dumps({**DEFAULT_SETTINGS, **(settings or {})}), time.time()))
    return get_user(uid)


def get_user(uid: str) -> dict | None:
    row = db.one("select id, email, persona, settings from users where id=?", (uid,))
    if row:
        row["settings"] = json.loads(row["settings"])
    return row


def authenticate(email: str, password: str) -> dict | None:
    row = db.one("select id, pw_hash from users where email=?", (email.strip().lower(),))
    if row and check_password(password, row["pw_hash"]):
        return get_user(row["id"])
    return None


def make_session(uid: str) -> str:
    now = int(time.time())
    return jwt.encode({"sub": uid, "iat": now, "exp": now + SESSION_HOURS * 3600}, _secret(),
                      algorithm="HS256")


def current_user(gigbid_session: str | None = Cookie(default=None)) -> dict:
    """FastAPI dependency: the signed-in user, or 401."""
    if not gigbid_session:
        raise HTTPException(401, "not signed in")
    try:
        claims = jwt.decode(gigbid_session, _secret(), algorithms=["HS256"])
    except jwt.PyJWTError as e:
        raise HTTPException(401, "session expired") from e
    user = get_user(claims["sub"])
    if not user:
        raise HTTPException(401, "unknown user")
    return user


def update_settings(uid: str, persona: str | None, settings: dict) -> dict:
    user = get_user(uid)
    merged = {**user["settings"], **{k: v for k, v in settings.items() if v is not None}}
    if merged.get("autonomy") not in {"suggest", "auto_skip_low_fit"}:
        raise HTTPException(422, "autonomy must be suggest or auto_skip_low_fit (never auto-send)")
    db.q("update users set settings=?, persona=? where id=?",
         (json.dumps(merged), persona or user["persona"], uid))
    return get_user(uid)
