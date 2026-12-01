"""Conversation graph (C1) against GigSim, fake LLM: intent, slots, approval interrupt, send
exactly once, edited text re-checked by compliance before anything leaves."""
from agent.runner import final_state, pending_approval, resume, session, stream_conversation


async def _start(g, thread_id, tid):
    _ = [x async for x in stream_conversation(g.conversation, {"thread_id": thread_id}, tid)]
    return await pending_approval(g.conversation, tid)


async def test_interview_request_gets_slots_and_waits():
    async with session("memory", both=True) as g:
        p = await _start(g, "th-01", "conv-t1")
        assert p["intent"] == "interview_request" and len(p["slots"]) == 3
        assert (await final_state(g.conversation, "conv-t1")).get("sent") is None
        _ = [x async for x in resume(g.conversation, "conv-t1", {"action": "approve"})]
        st = await final_state(g.conversation, "conv-t1")
    assert st["status"] == "sent" and st["sent"]["message_id"]


async def test_edit_with_contact_details_is_blocked():
    async with session("memory", both=True) as g:
        await _start(g, "th-02", "conv-t2")
        bad = {"action": "edit", "text": "Sure, just email me at me@example.com and we can talk."}
        _ = [x async for x in resume(g.conversation, "conv-t2", bad)]
        st = await final_state(g.conversation, "conv-t2")
    assert st["status"] == "blocked" and not st.get("sent")


async def test_negotiation_thread_for_ml_persona():
    async with session("memory", both=True) as g:
        p = await _start(g, "th-ml-01", "conv-t3")
    assert p["intent"] == "negotiation"
