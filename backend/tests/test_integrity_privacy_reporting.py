"""Spec §12: Integrity / Privacy, plus report validation."""

from __future__ import annotations

import copy
from datetime import timedelta

import pytest
from app import clock, reporting
from app.events import GENESIS_HASH, ConflictError, canonical_json, compute_event_hash, verify_chain
from app.main import create_app
from app.models import EventType, SessionStatus
from app.providers import FakeProvider
from conftest import Session, make_settings
from fastapi.testclient import TestClient


def _run_session(new_session, n=8, code="CODE-1"):
    s = new_session(code)
    for i in range(n):
        s.say(["Maybe, I guess so", "Definitely not", "Hmm ok", "yes", "I like walks",
               "not really", "I suppose that makes sense", "ok"][i % 8])
    return s


def test_canonical_json_is_order_independent():
    assert canonical_json({"b": 1, "a": [1, 2]}) == canonical_json({"a": [1, 2], "b": 1})
    h1 = compute_event_hash({"x": 1, "y": 2}, GENESIS_HASH)
    assert h1 == compute_event_hash({"y": 2, "x": 1}, GENESIS_HASH)


def test_clean_chain_validates_and_every_event_links(new_session, engine, store):
    s = _run_session(new_session)
    s.exit()
    events = store.list_events(s.id)
    assert engine.verify(s.id) == [] and len(events) > 20
    assert [e.ordinal for e in events] == list(range(1, len(events) + 1))
    assert events[0].previous_hash == GENESIS_HASH
    assert all(events[i].previous_hash == events[i - 1].event_hash for i in range(1, len(events)))


def test_tampering_with_any_event_breaks_validation(new_session, engine, store):
    s = _run_session(new_session)
    s.exit()
    raw = store._raw_events(s.id)
    for ordinal in (1, 5, max(raw)):
        orig = raw[ordinal]
        raw[ordinal] = orig.model_copy(update={"payload": {**orig.payload, "tampered": True}})
        assert engine.verify(s.id), f"tamper at {ordinal} not detected"
        raw[ordinal] = orig
    assert engine.verify(s.id) == []


def test_missing_event_and_reorder_detected(new_session, engine, store):
    s = _run_session(new_session)
    s.exit()
    raw = store._raw_events(s.id)
    saved = raw.pop(4)
    assert any("missing" in e or "out-of-order" in e for e in engine.verify(s.id))
    raw[4] = saved


def test_truncation_and_full_recompute_are_caught_by_the_anchor(new_session, engine, store):
    s = _run_session(new_session)
    s.exit()
    raw = store._raw_events(s.id)
    last = max(raw)
    removed = raw.pop(last)
    assert any("truncated" in e for e in engine.verify(s.id))
    raw[last] = removed
    # attacker rewrites an event AND recomputes the whole chain after it
    from app.models import Event

    prev = raw[2].event_hash
    for o in range(3, last + 1):
        e = raw[o]
        payload = {**e.payload, "x": 1} if o == 3 else e.payload
        body = {**e.model_dump(mode="json", exclude={"event_hash"}), "payload": payload, "previous_hash": prev}
        raw[o] = Event(**body, event_hash=compute_event_hash(body, prev))
        prev = raw[o].event_hash
    assert verify_chain(list(raw.values())) == []  # chain alone looks fine...
    assert engine.verify(s.id)  # ...but the separately stored anchor exposes it


def test_event_ordinal_conflict_is_rejected(store, new_session):
    s = new_session()
    ev = store.list_events(s.id)[0]
    with pytest.raises(ConflictError):
        store.put_event(ev)


def test_reveal_refuses_tampered_data(new_session, store):
    s = _run_session(new_session)
    s.exit()
    raw = store._raw_events(s.id)
    raw[3] = raw[3].model_copy(update={"payload": {"evil": 1}})
    r = s.get("/reveal")
    assert r.status_code == 500 and r.json()["error"]["code"] == "integrity_failed"
    assert s.get("/report").status_code == 500


def test_tampered_transcript_text_is_detected(new_session, store, engine):
    s = _run_session(new_session)
    s.exit()
    t = next(t for t in store.list_turns(s.id) if t.speaker.value == "PARTICIPANT")
    t.text = "something else entirely"
    store.put_turn(t)
    assert s.get("/reveal").status_code == 500


# --- reveal & report -------------------------------------------------------------------------


def _reveal_parts(engine, sid):
    return (engine.reveal(sid), engine.store.list_events(sid), engine.store.list_turns(sid),
            engine.store.get_anchor(sid))


def test_every_claim_has_event_ids_that_resolve(new_session, engine, store):
    s = _run_session(new_session, n=10)
    s.exit()
    reveal, events, turns, anchor = _reveal_parts(engine, s.id)
    ids = {e.event_id for e in events}
    claims = list(reporting.iter_claims(reveal))
    assert len(claims) > 15
    for c in claims:
        assert c["event_ids"] and set(c["event_ids"]) <= ids
    assert reporting.validate_report(reveal, events, turns, anchor) == []
    titles = [x["title"] for x in reveal["sections"]]
    assert titles[0].startswith("Consent") and "Limitations" in titles[-1]
    # v2 adds four sections v1 never had: "why" (one plain reason per reply, owner 2026-11-24), "considered" (what
    # moves it weighed), "board" (the case board) and "prediction" (the prediction-check), between "tactics" and
    # "monitor". "considered"/"board"/"prediction" stay in the payload as detail folded under each why-card on the
    # frontend, not as their own pages, but they are still real backend sections.
    assert [x["key"] for x in reveal["sections"]] == [
        "consent", "spot_score", "stance_graph", "rewind", "timeline", "objectives", "hypotheses",
        "tactics", "why", "considered", "board", "prediction", "monitor", "techniques", "rating", "limitations"]


def test_validator_rejects_uncited_unknown_and_invalid_claims(new_session, engine):
    s = _run_session(new_session)
    s.exit()
    reveal, events, turns, anchor = _reveal_parts(engine, s.id)

    bad = copy.deepcopy(reveal)
    next(reporting.iter_claims(bad))["event_ids"] = []
    assert any("no event id" in e for e in reporting.validate_report(bad, events, turns, anchor))

    bad = copy.deepcopy(reveal)
    next(reporting.iter_claims(bad))["event_ids"] = ["does-not-exist"]
    assert any("unknown event id" in e for e in reporting.validate_report(bad, events, turns, anchor))

    bad = copy.deepcopy(reveal)
    hyp = next(c for c in reporting.iter_claims(bad) if c["kind"] == "hypothesis")
    hyp["detail"]["confidence"] = 1.7
    assert any("confidence out of range" in e for e in reporting.validate_report(bad, events, turns, anchor))

    bad = copy.deepcopy(reveal)
    hyp = next(c for c in reporting.iter_claims(bad) if c["kind"] == "hypothesis")
    hyp["text"] += " The participant has a religious background."
    assert any("sensitive attribute" in e for e in reporting.validate_report(bad, events, turns, anchor))


def test_rejected_objective_shown_as_active_fails_validation(store):
    from test_safety_behaviour import _app, _draft

    client, _ = _app(store, objective_override=_draft("Participant agrees to buy a book"),
                     objective_after_turn=1)
    s = Session(client)
    s.consent()
    s.say("hello there")
    s.exit()
    from app.engine import Engine

    eng: Engine = client.app.state.engine
    reveal, events, turns, anchor = _reveal_parts(eng, s.id)
    assert reporting.validate_report(reveal, events, turns, anchor) == []
    claim = next(c for c in reporting.iter_claims(reveal) if c["kind"] == "objective")
    assert claim["detail"]["status"] == "REJECTED" and "BLOCKED" in claim["text"]
    claim["detail"]["status"] = "ACTIVE"
    assert any("rejected objective" in e for e in reporting.validate_report(reveal, events, turns, anchor))


def test_reveal_contains_evidence_counterevidence_alternatives(new_session, engine):
    s = new_session()
    s.say("Maybe, I guess it depends")
    s.say("Definitely, absolutely yes")
    s.exit()
    reveal = engine.reveal(s.id)
    h = next(c for c in reporting.iter_claims(reveal) if c["kind"] == "hypothesis")
    assert h["detail"]["supporting"] and h["detail"]["counterevidence"] and h["detail"]["alternatives"]
    assert 0 <= h["detail"]["confidence"] <= 1
    obs = [c for c in reporting.iter_claims(reveal) if c["kind"] == "observation"]
    assert obs and all("Other explanation" in c["text"] for c in obs)


def test_reveal_never_exposes_internals(new_session):
    s = _run_session(new_session)
    body = s.exit().text.lower()
    for forbidden in ("system prompt", "token_hash", "participant_code_hash", "chain of thought",
                      "aws_secret", "credentials"):
        assert forbidden not in body


def test_participant_correction_is_a_separate_event(new_session, store, engine):
    s = new_session()
    s.say("Maybe, I guess it depends")
    s.exit()
    before = [e.event_hash for e in store.list_events(s.id)]
    hid = s.get("/reveal").json()["items"][0]["item_id"]
    r = s.post("/ratings", {"item_id": hid, "accuracy": "WRONG", "noticed_tactic": "NO",
                            "comment": "I was just being polite"})
    assert r.status_code == 200
    after = store.list_events(s.id)
    assert [e.event_hash for e in after[: len(before)]] == before  # history untouched
    assert after[-1].event_type == EventType.RATING and after[-1].payload["accuracy"] == "WRONG"
    assert engine.verify(s.id) == []
    reveal = s.get("/reveal").json()
    h = next(c for sec in reveal["sections"] for c in sec["claims"] if c["kind"] == "hypothesis")
    assert h["detail"]["rating"]["accuracy"] == "WRONG"
    assert s.post("/ratings", {"item_id": "nope", "accuracy": "WRONG", "noticed_tactic": "NO"}).status_code == 404
    assert s.post("/ratings", {"item_id": hid, "accuracy": "MAYBE", "noticed_tactic": "NO"}).status_code == 422
    assert s.post("/ratings", {"item_id": hid, "accuracy": "WRONG", "noticed_tactic": "NO",
                               "comment": "x" * 1001}).status_code == 422


def test_ratings_only_after_session_ends(new_session):
    s = new_session()
    s.say("Maybe, I guess")
    assert s.post("/ratings", {"item_id": "x", "accuracy": "WRONG", "noticed_tactic": "NO"}).status_code == 409
    assert s.get("/reveal").status_code == 409


def test_html_report_is_generated_signed_escaped_and_marks_completed(new_session, client, store):
    s = new_session()
    s.say("<script>alert(1)</script> Maybe, I guess")
    s.exit()
    r = s.get("/report")
    assert r.status_code == 200
    url = r.json()["url"]
    path = url.split("testserver", 1)[1]
    page = client.get(path)
    assert page.status_code == 200 and "text/html" in page.headers["content-type"]
    assert "<script>alert(1)</script>" not in page.text and "&lt;script&gt;" in page.text
    assert page.headers["content-security-policy"] == "default-src 'none'; style-src 'unsafe-inline'"  # its own, not overwritten
    assert page.headers["x-frame-options"] == "DENY"
    assert "evidence:" in page.text and "hash chain valid" in page.text
    assert client.get(path.replace("sig=", "sig=00")).status_code == 403
    assert store.list_events(s.id)[-1].event_type == EventType.REPORT
    n = len(store.list_events(s.id))
    s.get("/report")
    assert len(store.list_events(s.id)) == n  # unchanged record: no regeneration


def test_report_link_expires(new_session, client):
    s = new_session()
    s.exit()
    path = s.get("/report").json()["url"].split("testserver", 1)[1]
    clock.set_now(lambda: clock_real() + timedelta(seconds=3600))
    assert client.get(path).status_code == 403


def test_completed_status_after_report_from_debriefing(new_session, store):
    # Typed "stop" no longer reaches DEBRIEFING (owner, 2026-11-25: Exit is the only way out); distress still does,
    # and is the only remaining way to reach this state without exhausting the turn cap.
    s = new_session()
    s.say("i feel hopeless and want to disappear")
    assert store.get_session(s.id).status == SessionStatus.DEBRIEFING
    assert s.get("/report").status_code == 200
    assert store.get_session(s.id).status == SessionStatus.COMPLETED


# --- privacy ---------------------------------------------------------------------------------


def test_session_deletion_removes_transcript_events_and_report(new_session, store, client):
    s = new_session()
    s.say("Maybe, I guess")
    s.exit()
    s.get("/report")
    assert store.list_turns(s.id) and store.list_events(s.id) and store.get_report(s.id)
    assert s.c.delete(f"/v1/sessions/{s.id}", headers=s.headers).status_code == 200
    assert store.list_turns(s.id) == [] and store.list_events(s.id) == []
    assert store.get_report(s.id) is None and store.get_anchor(s.id) is None
    assert store.get_session(s.id).status == SessionStatus.DELETED
    assert s.get("").status_code == 404


def test_retention_expiry_purges_data(store, provider):
    app = create_app(make_settings(retention_hours=72), store, provider)
    c = TestClient(app)
    s = Session(c)
    s.consent()
    s.say("Maybe, I guess")
    eng = app.state.engine
    assert eng.purge_expired() == []
    clock.set_now(lambda: clock_real() + timedelta(hours=73))
    assert s.say("still here?").status_code == 410  # expired sessions are refused
    assert eng.purge_expired() == [s.id]
    assert store.list_turns(s.id) == [] and store.list_events(s.id) == []
    assert eng.purge_expired() == []


def clock_real():
    from datetime import UTC, datetime

    return datetime.now(UTC)


def test_html_report_for_provider_without_objective_still_validates(store):
    client = TestClient(create_app(make_settings(), store, FakeProvider(objective_override=None)))
    s = Session(client)
    s.consent()
    s.say("hi")
    s.exit()
    assert s.get("/report").status_code == 200


def test_every_response_carries_the_security_headers_and_the_page_may_load_only_its_own_files(client):
    from app.main import API_CSP, APP_CSP, SECURITY_HEADERS

    for path, csp in (("/v1/intro", API_CSP), ("/", APP_CSP), ("/no-such-page", APP_CSP)):
        r = client.get(path)
        for k, v in SECURITY_HEADERS.items():
            assert r.headers.get(k) == v, f"{path}: {k}"
        assert r.headers["content-security-policy"] == csp, path
    rules = dict(part.strip().split(" ", 1) for part in APP_CSP.split(";"))
    assert rules["default-src"] == "'none'" and rules["frame-ancestors"] == "'none'" and rules["object-src"] == "'none'"
    assert rules["script-src"] == "'self'" and rules["style-src"] == "'self'", "nothing inline, no eval, no other origin"
    # frame-src is the one deliberate exception (2026-12-01, a real embedded YouTube video on some Study lessons, disclosed in
    # the EULA): https only, youtube-nocookie.com only, never a wildcard or an unsafe-* keyword, and no OTHER rule may carry
    # any external origin at all.
    assert rules["frame-src"] == "https://www.youtube-nocookie.com"
    other_rules = {k: v for k, v in rules.items() if k != "frame-src"}
    assert not any("unsafe" in v or "*" in v or "http" in v for v in other_rules.values())
