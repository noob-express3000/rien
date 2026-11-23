"""Owner, 2026-11-20: "Okay. What makes you say that? --- I keep getting this reply. Our AI should be smarter." When the normal
reply fails, a quick plain reply answers the last message; the fixed lines are the last resort and never repeat in a chat."""

from app import safety
from app.main import create_app
from app.models import EventType
from app.providers import FakeProvider
from conftest import Session, make_settings
from fastapi.testclient import TestClient


def _client(store, **kw):
    p = FakeProvider(**kw)
    return TestClient(create_app(make_settings(), store, p)), p


def test_writer_failure_gets_a_quick_reply_to_the_last_message(store):
    client, p = _client(store, fail_steps={"write_response"})
    s = Session(client)
    s.consent()
    r = s.say("67 mustang").json()
    assert "67 mustang" in r["entity_text"] and not safety.is_fallback(r["entity_text"])
    assert "quick_reply" in p.calls
    quick = [e for e in store.list_events(s.id) if e.event_type == EventType.MONITOR
             and "quick_reply" in e.payload["decision"]["categories"]]
    assert len(quick) == 1 and "no persuasion" in quick[0].payload["decision"]["reason"]


def test_quick_reply_that_breaks_a_rule_is_not_sent(store):
    client, p = _client(store, fail_steps={"write_response"})
    p.quick_reply = lambda ctx: ("most people agree, studies show 90% do", None)
    s = Session(client)
    s.consent()
    r = s.say("hello").json()
    assert safety.is_fallback(r["entity_text"])


def test_fixed_lines_never_repeat_in_a_chat(store):
    client, _ = _client(store, fail_steps={"write_response", "quick_reply"})
    s = Session(client)
    s.consent()
    lines = [s.say(f"message number {i}").json()["entity_text"] for i in range(len(safety.SAFE_FALLBACK_LINES))]
    assert all(safety.is_fallback(t) for t in lines)
    assert len(set(lines)) == len(lines)


def test_fallback_line_skips_used_lines():
    used = [safety.fallback_line(3)]
    assert safety.fallback_line(3, used) != used[0]
    assert safety.fallback_line(1) == safety.SAFE_FALLBACK_MESSAGE


def test_the_reveal_never_mentions_a_planner(store):
    """Owner, 2026-11-20: v1's reveal said "the selector changed the planner's first choice" on every turn, with no
    planner, when use_planner was off. v2 has no separate tactic-proposal step (use_planner and plan_tactic were
    removed entirely), so there is no planner to mention in the first place; this stays true unconditionally."""
    client = TestClient(create_app(make_settings(), store, FakeProvider(objective_after_turn=1)))
    s = Session(client)
    s.consent()
    for t in ["I think breaks are a waste of time", "no, really", "maybe", "I still think so", "ok"]:
        s.say(t)
    tactics = [e for e in store.list_events(s.id) if e.event_type == EventType.TACTIC]
    assert tactics and all(not e.payload.get("override_reason") for e in tactics)
    assert "planner" not in s.get("/reveal").text.lower()
