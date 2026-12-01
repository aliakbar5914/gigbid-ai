"""Encrypted OAuth token store (A4 / E4).

Tokens are encrypted with Fernet (AES-128-CBC + HMAC) using GIGBID_TOKEN_KEY from the
environment, stored per user and provider, and never logged. `EncryptedTokenStorage` implements
the MCP SDK's TokenStorage protocol, so the SDK's OAuth client reads and refreshes tokens
through it directly.

Generate a key once:
    python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import time

from cryptography.fernet import Fernet, InvalidToken
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

from apps.api import db


def _fernet() -> Fernet:
    key = os.getenv("GIGBID_TOKEN_KEY")
    if not key:
        if os.getenv("APP_ENV", "development") == "production":
            raise RuntimeError("GIGBID_TOKEN_KEY must be set in production")
        key = _dev_key()
    return Fernet(key.encode())


def _dev_key() -> str:
    """Development only: a stable key so local runs work without setup."""
    return base64.urlsafe_b64encode(hashlib.sha256(b"gigbid-dev-token-key").digest()).decode()


def save(user_id: str, provider: str, kind: str, data: dict) -> None:
    ct = _fernet().encrypt(json.dumps(data).encode()).decode()
    db.q("delete from oauth_tokens where user_id=? and provider=? and kind=?",
         (user_id, provider, kind))
    db.q("insert into oauth_tokens (user_id, provider, kind, ciphertext, updated) "
         "values (?,?,?,?,?)", (user_id, provider, kind, ct, time.time()))


def load(user_id: str, provider: str, kind: str) -> dict | None:
    row = db.one("select ciphertext from oauth_tokens where user_id=? and provider=? and kind=?",
                 (user_id, provider, kind))
    if not row:
        return None
    try:
        return json.loads(_fernet().decrypt(row["ciphertext"].encode()))
    except InvalidToken:  # key rotated without re-encrypting: treat as disconnected
        return None


def delete(user_id: str, provider: str) -> None:
    db.q("delete from oauth_tokens where user_id=? and provider=?", (user_id, provider))


def connected(user_id: str, provider: str) -> bool:
    return load(user_id, provider, "tokens") is not None


class EncryptedTokenStorage:
    """MCP SDK TokenStorage backed by the encrypted table above."""

    def __init__(self, user_id: str, provider: str = "upwork"):
        self.user_id, self.provider = user_id, provider

    async def get_tokens(self) -> OAuthToken | None:
        d = load(self.user_id, self.provider, "tokens")
        return OAuthToken(**d) if d else None

    async def set_tokens(self, tokens: OAuthToken) -> None:
        save(self.user_id, self.provider, "tokens", tokens.model_dump(mode="json"))

    async def get_client_info(self) -> OAuthClientInformationFull | None:
        d = load(self.user_id, self.provider, "client_info")
        return OAuthClientInformationFull(**d) if d else None

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        save(self.user_id, self.provider, "client_info", client_info.model_dump(mode="json"))
