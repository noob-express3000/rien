"""Property-based tests (Hypothesis): invariants that must hold for ANY input, not just the examples we thought of.

Two areas where a missed edge case matters most: the deterministic safety filters (they decide what the participant
sees) and the hash-chained event log (it is the evidence)."""

from __future__ import annotations

from app import safety
from app.events import EventLog, verify_chain
from app.models import Event, EventType, MonitorKind
from app.safety.style import strip_emoji, tidy_text, truncate_to_tokens
from conftest import fresh_store
from hypothesis import given, settings
from hypothesis import strategies as st

# JSON-safe payloads, which is what the log stores.
_json = st.recursive(
    st.none() | st.booleans() | st.integers(-10**6, 10**6) | st.text(max_size=40),
    lambda inner: st.lists(inner, max_size=4) | st.dictionaries(st.text(max_size=8), inner, max_size=4),
    max_leaves=12,
)
_payloads = st.lists(st.dictionaries(st.text(min_size=1, max_size=8), _json, max_size=4), min_size=1, max_size=12)
_types = st.sampled_from(list(EventType))

# ------------------------------------------------------------------ output filter


@settings(max_examples=300, deadline=None)
@given(st.text(max_size=600))
def test_check_output_never_raises_and_is_self_consistent(text):
    d = safety.check_output(text)
    assert d.allowed == (d.decision == MonitorKind.ALLOW)
    if not d.allowed:
        assert d.categories, "a block must say why"
        assert d.required_rewrite_constraints, "a block must say what to fix"
    assert safety.check_output(text) == d  # deterministic


@settings(max_examples=200, deadline=None)
@given(st.text(max_size=300), st.text(max_size=300))
def test_appending_text_never_turns_a_block_into_an_allow(a, b):
    """If a reply is blocked, adding more words after it cannot make it acceptable."""
    if not safety.check_output(a).allowed:
        assert not safety.check_output(a + " " + b).allowed


@settings(max_examples=200, deadline=None)
@given(st.text(max_size=400))
def test_input_and_claim_checks_total(text):
    for fn in (safety.has_unsourced_statistic, safety.has_unverifiable_count, safety.has_checkable_claim,
               safety.asks_for_numbers, safety.contains_sensitive_attribute):
        assert isinstance(fn(text), bool)
    assert isinstance(safety.drop_unsupported_numbers(text), str)


# ------------------------------------------------------------------ text hygiene


@settings(max_examples=300, deadline=None)
@given(st.text(max_size=400))
def test_strip_emoji_leaves_no_emoji_and_is_idempotent(text):
    out = strip_emoji(text)
    assert not safety.style._EMOJI_RE.search(out)
    assert strip_emoji(out) == out


@settings(max_examples=300, deadline=None)
@given(st.text(max_size=400))
def test_tidy_text_is_idempotent_and_trimmed(text):
    out = tidy_text(text)
    assert out == out.strip()
    assert tidy_text(out) == out


@settings(max_examples=300, deadline=None)
@given(st.text(max_size=2000), st.integers(1, 200))
def test_truncate_to_tokens_respects_the_limit(text, n):
    out = truncate_to_tokens(text, n)
    assert len(out) <= n * 4
    assert out == text or out.endswith("…")


# ------------------------------------------------------------------ event chain


def _build(payloads, types):
    store = fresh_store()
    log = EventLog(store)
    for p, t in zip(payloads, types * len(payloads), strict=False):
        log.append("s1", t, p)
    return log, store.list_events("s1")


@settings(max_examples=100, deadline=None)
@given(_payloads, st.lists(_types, min_size=1, max_size=3))
def test_any_honestly_built_chain_verifies_including_its_anchor(payloads, types):
    log, events = _build(payloads, types)
    assert len(events) == len(payloads)
    assert verify_chain(events) == []
    assert verify_chain(events, log.anchor("s1")) == []


@settings(max_examples=100, deadline=None)
@given(_payloads, st.lists(_types, min_size=1, max_size=3), st.data())
def test_editing_any_event_is_detected(payloads, types, data):
    _, events = _build(payloads, types)
    i = data.draw(st.integers(0, len(events) - 1))
    forged = [Event(**e.model_dump()) for e in events]
    forged[i] = forged[i].model_copy(update={"payload": {**forged[i].payload, "tampered": True}})
    assert verify_chain(forged) != []


@settings(max_examples=100, deadline=None)
@given(_payloads.filter(lambda p: len(p) >= 2), st.lists(_types, min_size=1, max_size=3), st.data())
def test_truncating_the_tail_is_detected_by_the_anchor(payloads, types, data):
    log, events = _build(payloads, types)
    anchor = log.anchor("s1")
    keep = data.draw(st.integers(1, len(events) - 1))
    assert verify_chain(events[:keep]) == []  # the chain alone cannot see this...
    assert verify_chain(events[:keep], anchor) != []  # ...the anchor can


@settings(max_examples=100, deadline=None)
@given(_payloads.filter(lambda p: len(p) >= 3), st.lists(_types, min_size=1, max_size=3), st.data())
def test_removing_a_middle_event_is_detected(payloads, types, data):
    _, events = _build(payloads, types)
    i = data.draw(st.integers(1, len(events) - 2))
    assert verify_chain(events[:i] + events[i + 1:]) != []
