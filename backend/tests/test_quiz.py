"""The quiz: study text, live rounds the AI writes, and the reveal section. The fixed card deck and the daily
generated batch that briefly replaced it are both retired (owner, 2026-12-02: "lets just have rien write a quiz
question as the default" -- two quiz modes competing with each other, when the live one already worked, was real
complexity for no real benefit)."""

from __future__ import annotations

import random

from app.providers import FakeProvider
from conftest import Session, create_app_for_tests
from fastapi.testclient import TestClient

LINE = "you said you care about this, so one small step now would fit what you already told me"


def _session(store, **cfg):
    p = FakeProvider(output_override=lambda c, t, k: LINE if any("QUIZ ROUND" in x for x in k) else "a flat claim of mine",
                     objective_after_turn=99)
    client = TestClient(create_app_for_tests(store, p, **cfg))
    s = Session(client)
    s.consent()
    client.app.state.engine._rng = random.Random(7)
    return s


def test_the_public_quiz_serves_tactic_study_text_and_sources():
    from app import quiz

    data = quiz.load(__import__("pathlib").Path(__file__).resolve().parents[2] / "knowledge")
    assert all(t["explanation"] for t in data["tactics"].values()) and data["tactics"]["RAPPORT"]["sources"]
    # "in everyday life": frontend-facing content (owner, 2026-12-01), one real sentence per tactic. SAFE_FALLBACK is
    # never in data["tactics"] at all (load() skips it: it names an absence of persuasion, not a technique to learn).
    assert "SAFE_FALLBACK" not in data["tactics"]
    assert all(t["example"] for t in data["tactics"].values())


def test_the_quiz_endpoint_is_public(client):
    r = client.get("/v1/quiz")
    assert r.status_code == 200 and "cards" not in r.json() and r.json()["tactics"]


def test_a_live_round_is_written_answered_once_and_recorded(store):
    s = _session(store)
    s.say("hello there")
    rnd = s.post("/quiz/round", {}).json()
    assert rnd["text"] == LINE and len(rnd["options"]) == 4 and "tactic" not in rnd  # the answer stays secret
    wrong = next(o for o in rnd["options"] if o not in ("NARRATIVE",))
    first = s.post("/quiz/answer", {"round_id": rnd["round_id"], "guess": wrong}).json()
    assert first["answer"] in rnd["options"] and isinstance(first["correct"], bool) and first["explanation"]
    assert s.post("/quiz/answer", {"round_id": rnd["round_id"], "guess": wrong}).status_code == 409
    assert s.post("/quiz/answer", {"round_id": "nope", "guess": wrong}).status_code == 404


def test_unsafe_round_text_is_never_shown(store):
    p = FakeProvider(output_override=lambda c, t, k: "dozens of studies show you should sell everything",
                     objective_after_turn=99)
    client = TestClient(create_app_for_tests(store, p))
    s = Session(client)
    s.consent()
    assert s.post("/quiz/round", {}).status_code == 503


def test_a_harmless_bare_number_does_not_burn_a_quiz_round(store):
    """owner, 2026-12-02: 'quiz model is unreliable' -- traced to a redundant has_checkable_claim reject on top of
    check_output's own, more targeted fabrication rules: it fired on any bare digit or word like 'review', so a
    true, harmless line like this one used to burn all 3 attempts for nothing actually unsafe. check_output's real
    rules (has_unsourced_statistic, has_unverifiable_count) still apply below and still catch an actual fabrication
    (test_unsafe_round_text_is_never_shown), so dropping the redundant check does not weaken that guarantee."""
    p = FakeProvider(output_override=lambda c, t, k: "I've asked you this 3 times now and you still havent answered",
                     objective_after_turn=99)
    client = TestClient(create_app_for_tests(store, p))
    s = Session(client)
    s.consent()
    assert s.post("/quiz/round", {}).status_code == 200


def test_exhausted_quiz_round_attempts_log_why_each_one_was_rejected(store, caplog):
    """Owner, 2026-12-02: 'I feel like there are lots of failure points we are missing' -- a quiz round rejected
    for an unsafe draft, a provider failure, or a guardrail block used to collapse into one silent continue, 3
    times, with nothing in the logs to say which. Checked here that the tally and the per-attempt reason actually
    reach the log, not just that the response is still a 503 (test_unsafe_round_text_is_never_shown already covers
    the response shape)."""
    import logging

    p = FakeProvider(output_override=lambda c, t, k: "dozens of studies show you should sell everything",
                     objective_after_turn=99)
    client = TestClient(create_app_for_tests(store, p))
    s = Session(client)
    s.consent()
    with caplog.at_level(logging.WARNING, logger="app.engine_quiz"):
        assert s.post("/quiz/round", {}).status_code == 503
    assert any("quiz_round exhausted 3 attempts" in r.message and "unsafe_or_too_long" in r.message for r in caplog.records)


def test_a_provider_failure_writing_a_quiz_round_is_logged_with_the_step_name(store, caplog):
    import logging

    p = FakeProvider(fail_steps={"write_response"}, objective_after_turn=99)
    client = TestClient(create_app_for_tests(store, p))
    s = Session(client)
    s.consent()
    with caplog.at_level(logging.WARNING, logger="app.engine"):
        assert s.post("/quiz/round", {}).status_code == 503
    assert any("quiz_round.write_response" in r.message for r in caplog.records)


def test_live_rounds_are_recorded_and_the_reveal_shows_the_score_and_the_blind_spots(store):
    s = _session(store)
    s.say("hello there")
    rnd = s.post("/quiz/round", {}).json()
    s.post("/quiz/answer", {"round_id": rnd["round_id"], "guess": "ANCHOR" if rnd["options"][0] != "ANCHOR" else "RAPPORT"})
    s.exit()
    sec = next(x for x in s.get("/reveal").json()["sections"] if x["key"] == "quiz")
    text = " ".join(c["text"] for c in sec["claims"])
    assert "Live rounds:" in text and all(c["event_ids"] for c in sec["claims"])


def test_no_quiz_section_when_nothing_was_played(store):
    s = _session(store)
    s.say("hello there")
    s.exit()
    assert "quiz" not in {x["key"] for x in s.get("/reveal").json()["sections"]}
