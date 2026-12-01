"""API end to end on the fake LLM (0 paid calls): sign up, run a job (background + SSE), approve
from the API, tenant isolation, health, memory viewer, analytics, conversation approval."""
import time

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    from apps.api.main import app
    with TestClient(app) as c:
        yield c


def _signup(c, email, persona="fullstack_dev"):
    c.cookies.clear()
    r = c.post("/api/auth/signup", json={"email": email, "password": "password123",
                                         "persona": persona})
    assert r.status_code == 200, r.text
    return r.json()


def _wait(c, tid, timeout=240):
    t0 = time.time()
    while time.time() - t0 < timeout:
        s = c.get(f"/api/runs/{tid}/summary").json()
        if s["status"] not in {"running", "unknown"} or s["awaiting_approval"]:
            return s
        time.sleep(0.5)
    raise AssertionError("run did not finish")


def test_health_and_auth_required(client):
    h = client.get("/api/health").json()
    assert h["marketplace"] == "ok" and h["llm_backend"] == "fake"
    client.cookies.clear()
    assert client.get("/api/jobs").status_code == 401
    assert "X-Trace-Id" in client.get("/api/health").headers


def test_run_stream_approve_exactly_once(client):
    _signup(client, "a@test.io")
    r = client.post("/api/jobs/up-17707/run").json()
    tid = r["thread_id"]
    s = _wait(client, tid)
    assert s["awaiting_approval"], s
    events = client.get(f"/api/runs/{tid}/events").text
    assert '"node": "supervisor"' in events and "__done__" in events
    detail = client.get(f"/api/runs/{tid}").json()
    assert detail["pending"]["dry_run_preview"]["connects_cost"] > 0
    assert detail["fit"]["matches"] and detail["evidence"]
    # edit must be long enough; reject needs a reason
    assert client.post(f"/api/approvals/{tid}", json={"action": "reject"}).status_code == 422
    ok = client.post(f"/api/approvals/{tid}", json={"action": "approve"}).json()
    assert ok["status"] == "submitted" and ok["submission"]["proposal_id"]
    again = client.post(f"/api/approvals/{tid}", json={"action": "approve"})
    assert again.status_code == 409  # nothing pending any more: no second submission
    board = client.get("/api/pipeline").json()["board"]
    assert any(c["thread_id"] == tid for c in board["submitted"])
    assert client.get("/api/analytics").json()["connects"]["proposals"] == 1


def test_tenant_isolation(client):
    _signup(client, "owner@test.io")
    tid = client.post("/api/jobs/syn-02/run").json()["thread_id"]
    assert _wait(client, tid)["status"] == "skipped"  # scam skipped before any writing
    _signup(client, "intruder@test.io")
    assert client.get(f"/api/runs/{tid}").status_code == 404
    assert client.post(f"/api/approvals/{tid}", json={"action": "approve"}).status_code == 404


def test_reject_with_reason_and_memory_viewer(client):
    _signup(client, "b@test.io")
    tid = client.post("/api/jobs/syn-03/run").json()["thread_id"]
    assert _wait(client, tid)["awaiting_approval"]
    r = client.post(f"/api/approvals/{tid}", json={"action": "reject", "reason": "too generic"})
    assert r.json()["status"] == "rejected"
    a = client.get("/api/analytics").json()
    assert a["top_rejection_reasons"][0][0] == "too generic"
    assert client.get("/api/memory").json() == {"style": [], "outcome": []}


def test_conversation_reply_needs_approval(client):
    _signup(client, "c@test.io")
    threads = client.get("/api/messages").json()
    assert any(t["thread_id"] == "th-01" for t in threads)
    tid = client.post("/api/messages/th-01/draft").json()["thread_id"]
    p = client.get(f"/api/approvals/{tid}").json()
    assert p["kind"] == "message_approval" and p["intent"] == "interview_request"
    assert p["slots"], "interview request should come with calendar slots"
    r = client.post(f"/api/approvals/{tid}", json={"action": "approve"}).json()
    assert r["status"] == "sent"


def test_settings_never_allow_auto_send(client):
    _signup(client, "d@test.io")
    assert client.put("/api/settings", json={"autonomy": "auto_send"}).status_code == 422
    r = client.put("/api/settings", json={"autonomy": "auto_skip_low_fit",
                                          "persona": "ml_engineer"})
    assert r.json()["persona"] == "ml_engineer"
