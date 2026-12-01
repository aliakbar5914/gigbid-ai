# gateway/app.py  (synthetic sample code)
import time

import httpx
from fastapi import FastAPI, Header, HTTPException, Request

VLLM_URL = "http://vllm:8000/v1/chat/completions"
RATE_PER_MIN = {"default": 60}
app = FastAPI()
_buckets: dict[str, tuple[float, float]] = {}


def allow(tenant: str) -> bool:
    rate = RATE_PER_MIN.get(tenant, RATE_PER_MIN["default"]) / 60.0
    tokens, last = _buckets.get(tenant, (rate * 60, time.monotonic()))
    now = time.monotonic()
    tokens = min(rate * 60, tokens + (now - last) * rate)
    if tokens < 1:
        _buckets[tenant] = (tokens, now)
        return False
    _buckets[tenant] = (tokens - 1, now)
    return True


@app.post("/v1/summarize")
async def summarize(request: Request, x_tenant_key: str = Header(...)):
    tenant = await lookup_tenant(x_tenant_key)  # raises 401 for unknown keys
    if not allow(tenant):
        raise HTTPException(429, "rate limit exceeded")
    body = await request.json()
    async with httpx.AsyncClient(timeout=30) as client:
        for attempt in range(2):
            try:
                r = await client.post(VLLM_URL, json=body)
                r.raise_for_status()
                log_usage(tenant, r.json().get("usage", {}))  # metadata only
                return r.json()
            except (httpx.TimeoutException, httpx.HTTPStatusError):
                if attempt == 1:
                    raise HTTPException(503, "model server unavailable")
