"""Connect a user's Upwork account to GigBid (A4): OAuth 2.1 + PKCE against the official Upwork
MCP server, using the MCP SDK's OAuth client.

Web flow (no browser automation, no cookies scraped, no passwords seen by GigBid):
  1. POST /api/upwork/connect -> we open an MCP session with an OAuthClientProvider. The SDK
     discovers Upwork's authorization server, registers the client (or uses UPWORK_CLIENT_ID),
     builds the PKCE authorization URL and calls our `redirect_handler`, which hands that URL
     back to the browser.
  2. The user signs in on Upwork and approves. Upwork redirects to UPWORK_REDIRECT_URI
     (/api/upwork/callback?code=..&state=..).
  3. The callback resolves the waiting `callback_handler`; the SDK exchanges the code for tokens
     and stores them through EncryptedTokenStorage. We then list the server's tools once to
     confirm the connection and record which tools map onto the marketplace port.
"""
from __future__ import annotations

import asyncio
import logging
import os
from urllib.parse import parse_qs, urlparse

from apps.api.auth.token_store import EncryptedTokenStorage

UPWORK_MCP_URL = os.getenv("UPWORK_MCP_URL", "https://mcp.upwork.com/mcp")
log = logging.getLogger(__name__)

_pending: dict[str, asyncio.Future] = {}   # OAuth state -> future(code, state)
_status: dict[str, dict] = {}              # user id -> {"state": ..., "tools": [...]}


def provider_for(user_id: str, redirect_handler=None, callback_handler=None):
    from mcp.client.auth import OAuthClientProvider
    from mcp.shared.auth import OAuthClientMetadata
    redirect = os.getenv("UPWORK_REDIRECT_URI", "http://localhost:8000/api/upwork/callback")
    meta = OAuthClientMetadata(client_name="GigBid", redirect_uris=[redirect],
                               grant_types=["authorization_code", "refresh_token"],
                               response_types=["code"], token_endpoint_auth_method="none")
    return OAuthClientProvider(server_url=UPWORK_MCP_URL, client_metadata=meta,
                               storage=EncryptedTokenStorage(user_id),
                               redirect_handler=redirect_handler,
                               callback_handler=callback_handler)


async def start_connect(user_id: str, timeout: float = 20) -> str:
    """Begin the flow; return the Upwork authorization URL for the browser."""
    url_ready: asyncio.Future = asyncio.get_running_loop().create_future()

    async def redirect_handler(auth_url: str) -> None:
        state = parse_qs(urlparse(auth_url).query).get("state", [""])[0]
        _pending[state] = asyncio.get_running_loop().create_future()
        _status[user_id] = {"state": "waiting_for_user", "oauth_state": state}
        if not url_ready.done():
            url_ready.set_result(auth_url)

    async def callback_handler() -> tuple[str, str | None]:
        state = _status[user_id]["oauth_state"]
        return await asyncio.wait_for(_pending[state], timeout=600)

    async def run():
        from langchain_mcp_adapters.client import MultiServerMCPClient
        try:
            client = MultiServerMCPClient({"upwork": {
                "transport": "streamable_http", "url": UPWORK_MCP_URL,
                "auth": provider_for(user_id, redirect_handler, callback_handler)}})
            async with client.session("upwork") as s:
                tools = [t.name for t in (await s.list_tools()).tools]
            _status[user_id] = {"state": "connected", "tools": tools}
        except Exception as e:  # shown in Settings; never includes tokens
            log.warning("Upwork connect failed for %s: %s", user_id, type(e).__name__)
            _status[user_id] = {"state": "failed", "error": type(e).__name__}
            if not url_ready.done():
                url_ready.set_exception(e)

    asyncio.create_task(run())
    return await asyncio.wait_for(url_ready, timeout)


def finish_connect(code: str, state: str) -> bool:
    fut = _pending.pop(state, None)
    if fut is None or fut.done():
        return False
    fut.set_result((code, state))
    return True


def status(user_id: str) -> dict:
    return _status.get(user_id, {"state": "not_connected"})
