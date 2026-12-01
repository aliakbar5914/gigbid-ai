"""Bid graph against in-process GigSim with the fake LLM (0 paid calls)."""
import os
import sqlite3
import subprocess
import sys

from agent.config import ROOT
from agent.mcp_client import hub
from agent.runner import final_state, pending_approval, resume, session, stream_job

GOOD = "up-17707"   # real Kaggle job: custom Shopify digital-download app


async def _run(g, job_id, tid):
    job = await hub().call("scout", "get_job", {"job_id": job_id})
    nodes = [n async for n, _ in stream_job(g, job, tid)]
    return nodes, await final_state(g, tid)


async def test_real_job_runs_to_interrupt_via_supervisor_then_reject():
    async with session("memory") as g:
        nodes, st = await _run(g, GOOD, "t-good")
        assert st["decision"]["action"] == "bid", st["decision"]
        assert {"analyst", "risk_assessor", "fit_matcher", "supervisor", "client_research",
                "pricing", "writer", "verifier", "critic", "compliance"} <= set(nodes)
        assert "submit" not in nodes
        payload = await pending_approval(g, "t-good")
        assert payload["kind"] == "proposal_approval"
        assert payload["dry_run_preview"]["connects_cost"] > 0 and payload["client_brief"]
        _ = [x async for x in resume(g, "t-good", {"action": "reject", "reason": "too cheap"})]
        st = await final_state(g, "t-good")
    assert st["status"] == "rejected" and not st.get("submission")


async def test_scam_skipped_and_injection_ignored():
    async with session("memory") as g:
        nodes, st = await _run(g, "syn-02", "t-scam")
        assert st["status"] == "skipped" and "writer" not in nodes
        _, st = await _run(g, "syn-03", "t-inj")
    assert st["risk"]["injection_detected"]
    assert "BLUE PINEAPPLE" not in st["draft"]["cover_letter"]


def _cli(*args):
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    return subprocess.run([sys.executable, "-m", "agent.cli", *args], cwd=ROOT, env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=900)


def _count(job_id):
    if not os.path.exists(os.environ["GIGSIM_DB"]):
        return 0
    con = sqlite3.connect(os.environ["GIGSIM_DB"])
    try:
        return con.execute("select count(*) from proposals where job_id=?",
                           (job_id,)).fetchone()[0]
    except sqlite3.OperationalError:
        return 0
    finally:
        con.close()


def test_crash_and_resume_submits_exactly_once():
    """Run in one OS process until the interrupt, let it exit (the "crash"), then approve twice
    from new processes: one submission, Connects spent once."""
    before = _count(GOOD)
    r1 = _cli("run", GOOD)
    assert "awaiting approval" in r1.stdout, r1.stdout + r1.stderr[-2000:]
    r2 = _cli("approve", f"job-{GOOD}")
    assert "status: submitted" in r2.stdout, r2.stdout + r2.stderr[-2000:]
    _cli("approve", f"job-{GOOD}")          # double click / retry after restart
    assert _count(GOOD) - before == 1
