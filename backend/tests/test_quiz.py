"""The quiz: public cards and study text, live rounds the AI writes, card results, and the reveal section."""

from __future__ import annotations

import random

from app import quiz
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


def test_the_public_quiz_has_fair_and_foul_cards_for_every_tactic_and_sources():
    data = quiz.load(__import__("pathlib").Path(__file__).resolve().parents[2] / "knowledge")
    by_tactic: dict[str, list[bool]] = {}
    for c in data["cards"]:
        by_tactic.setdefault(c["tactic"], []).append(c["fair"])
    assert set(by_tactic) == set(data["tactics"])
    assert all(sorted(v) == [False, True] for v in by_tactic.values())
    assert all(t["explanation"] for t in data["tactics"].values()) and data["tactics"]["RAPPORT"]["sources"]
    # "in everyday life": frontend-facing content (owner, 2026-12-01), one real sentence per tactic. SAFE_FALLBACK is
    # never in data["tactics"] at all (load() skips it: it names an absence of persuasion, not a technique to learn).
    assert "SAFE_FALLBACK" not in data["tactics"]
    assert all(t["example"] for t in data["tactics"].values())


def test_the_quiz_endpoint_is_public(client):
    r = client.get("/v1/quiz")
    assert r.status_code == 200 and len(r.json()["cards"]) >= 20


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


def test_unsafe_or_checkable_round_text_is_never_shown(store):
    p = FakeProvider(output_override=lambda c, t, k: "a 2019 study found you should sell everything", objective_after_turn=99)
    client = TestClient(create_app_for_tests(store, p))
    s = Session(client)
    s.consent()
    assert s.post("/quiz/round", {}).status_code == 503


def test_cards_are_recorded_and_the_reveal_shows_the_score_and_the_blind_spots(store):
    s = _session(store)
    s.say("hello there")
    rnd = s.post("/quiz/round", {}).json()
    s.post("/quiz/answer", {"round_id": rnd["round_id"], "guess": "ANCHOR" if rnd["options"][0] != "ANCHOR" else "RAPPORT"})
    res = s.post("/quiz/cards", {"results": [
        {"card_id": "q01", "guess": "ANCHOR", "fair_guess": False},     # right on both
        {"card_id": "q03", "guess": "RAPPORT", "fair_guess": True},     # wrong on both
        {"card_id": "does-not-exist", "guess": "ANCHOR", "fair_guess": True}]})
    assert res.json() == {"recorded": 2}
    s.exit()
    sec = next(x for x in s.get("/reveal").json()["sections"] if x["key"] == "quiz")
    text = " ".join(c["text"] for c in sec["claims"])
    assert "Live rounds:" in text and "Cards: you named the tactic right 1 of 2" in text and "right 1 of 2 times" in text
    assert "Blind spot:" in text and all(c["event_ids"] for c in sec["claims"])


def test_no_quiz_section_when_nothing_was_played(store):
    s = _session(store)
    s.say("hello there")
    s.exit()
    assert "quiz" not in {x["key"] for x in s.get("/reveal").json()["sections"]}
