"""Encrypted token store, promotion rules and the conversation graph's scam handling."""
from apps.api import db
from apps.api.auth import token_store


def test_tokens_are_encrypted_at_rest():
    token_store.save("u_t", "upwork", "tokens",
                     {"access_token": "secret-abc", "token_type": "Bearer"})
    raw = db.one("select ciphertext from oauth_tokens where user_id='u_t'")["ciphertext"]
    assert "secret-abc" not in raw
    assert token_store.load("u_t", "upwork", "tokens")["access_token"] == "secret-abc"
    assert token_store.connected("u_t", "upwork")
    token_store.delete("u_t", "upwork")
    assert not token_store.connected("u_t", "upwork")


def test_style_rule_promoted_only_after_two_edits():
    from agent.memory.promotion_rules import record_edit
    from agent.memory.store import style_rules
    before = "I am passionate about code. You need a Stripe checkout built well and fast."
    after = "You need a Stripe checkout built well and fast."
    assert record_edit("u_m", "t1", before, after) == []          # one observation: staged
    assert record_edit("u_m", "t2", before, after)                 # second thread: promoted
    assert any("warm-up" in r for r in style_rules("u_m"))


def test_outcome_memory_needs_three_outcomes():
    from agent.memory.promotion_rules import record_outcome
    from agent.memory.store import outcome_notes
    assert not record_outcome("u_o", "shopify_app", "p1", "replied")
    assert not record_outcome("u_o", "shopify_app", "p2", "lost")
    assert record_outcome("u_o", "shopify_app", "p3", "hired")
    assert outcome_notes("u_o", "shopify_app")["reply_rate"] == 0.67
