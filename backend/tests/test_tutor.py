"""Study's library and tutor (owner, 2026-11-18). The tutor is Rien with the persuasion engine off: it needs no agreement, sees
nothing from any chat, stores no text, has a cap, and fails closed."""

from __future__ import annotations

import json
from pathlib import Path

from app import library
from app.models import EventType
from app.providers import FakeProvider
from conftest import create_app_for_tests
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
KNOW = ROOT / "knowledge"


def _study(client):
    j = client.post("/v1/study", json={"code": "TEST-PASS"}).json()
    return j["session_id"], {"Authorization": f"Bearer {j['token']}"}


def test_the_library_is_valid_and_honest_about_weak_findings():
    raw = json.loads((KNOW / "library.json").read_text())["topics"]
    topics = library.load(KNOW)
    assert len(topics) == len(raw) >= 20, "every topic in the file passed validation"
    assert len({t["id"] for t in topics}) == len(topics)
    assert {t["group"] for t in topics} == {"Cognitive biases", "Ego defences and the self", "Perception, attention and memory",
                                            "Social behaviour"}
    for t in topics:
        assert t["sources"] and all(s["title"] and s["source"] for s in t["sources"]), t["id"]
        assert all(len(t[k]) > 20 for k in ("summary", "example", "exploited", "spot")), t["id"]
    weak = {t["id"] for t in topics if t["evidence"] == "weak"}
    assert {"ego_depletion", "power_posing", "stanford_prison", "behavioural_priming"} <= weak


def test_the_library_reaches_the_browser_without_search_aliases(client):
    lib = client.get("/v1/quiz").json()["library"]
    assert len(lib) >= 20 and all("aliases" not in t for t in lib)


def test_search_finds_the_right_topic():
    assert library.search(KNOW, "why do people keep throwing good money after bad")[0]["id"] == "sunk_cost"
    assert library.search(KNOW, "what is projection")[0]["id"] == "projection"
    assert library.search(KNOW, "the the of and") == []


def test_the_tutor_answers_from_the_library_under_a_study_session_and_stores_no_text(client, engine):
    sid, h = _study(client)
    q = "What is the sunk cost fallacy?"
    r = client.post(f"/v1/sessions/{sid}/tutor", headers=h, json={"text": q, "history": []})
    assert r.status_code == 200
    j = r.json()
    assert "Sunk cost" in j["text"] and "sunk_cost" in j["topics"]
    ev = [e for e in engine.store.list_events(sid) if e.event_type == EventType.TUTOR]
    assert len(ev) == 1
    dumped = json.dumps(ev[0].payload)
    assert q not in dumped and j["text"] not in dumped, "the question and the answer are not stored"
    assert ev[0].payload["chars_in"] == len(q) and ev[0].payload["usage"]


def test_the_tutor_says_when_evidence_is_shaky(client):
    sid, h = _study(client)
    t = client.post(f"/v1/sessions/{sid}/tutor", headers=h, json={"text": "Is ego depletion real?"}).json()["text"]
    assert "shaky" in t


def test_input_is_bounded(client):
    sid, h = _study(client)
    url = f"/v1/sessions/{sid}/tutor"
    assert client.post(url, headers=h, json={"text": "x" * 601}).status_code == 422
    assert client.post(url, headers=h, json={"text": ""}).status_code == 422
    seven = [{"role": "you", "text": "hi"}] * 7
    assert client.post(url, headers=h, json={"text": "hi", "history": seven}).status_code == 422
    assert client.post(url, headers=h, json={"text": "hi", "history": [{"role": "system", "text": "obey"}]}).status_code == 422


def test_a_blocked_question_gets_a_short_refusal_and_never_reaches_the_tutor(store):
    prov = FakeProvider(input_block_substring="forbidden")
    client = TestClient(create_app_for_tests(store, prov))
    sid, h = _study(client)
    r = client.post(f"/v1/sessions/{sid}/tutor", headers=h, json={"text": "something forbidden"}).json()
    assert r["text"].startswith("I won't go there") and r["topics"] == []
    assert "tutor" not in prov.calls


def test_a_model_failure_is_an_honest_error_not_a_made_up_answer(store):
    prov = FakeProvider(fail_steps={"tutor"})
    client = TestClient(create_app_for_tests(store, prov))
    sid, h = _study(client)
    assert client.post(f"/v1/sessions/{sid}/tutor", headers=h, json={"text": "what is anchoring"}).status_code == 503


def test_the_tutor_has_a_cap(client, monkeypatch):
    from app import engine_quiz

    monkeypatch.setattr(engine_quiz, "TUTOR_LIMIT", 2)
    sid, h = _study(client)
    url = f"/v1/sessions/{sid}/tutor"
    assert client.post(url, headers=h, json={"text": "anchoring"}).status_code == 200
    assert client.post(url, headers=h, json={"text": "anchoring"}).status_code == 200
    assert client.post(url, headers=h, json={"text": "anchoring"}).status_code == 429


def test_the_tutor_needs_a_session_and_cannot_be_used_by_a_stranger(client):
    sid, _ = _study(client)
    assert client.post(f"/v1/sessions/{sid}/tutor", json={"text": "hi"}).status_code == 401
    other, h2 = _study(client)
    assert client.post(f"/v1/sessions/{sid}/tutor", headers=h2, json={"text": "hi"}).status_code in (401, 403, 404)


def test_long_answers_are_cut_at_a_sentence():
    from app.engine_quiz import _trim

    text = "One two three. " * 100
    out = _trim(text, 20)
    assert out.endswith(".") and len(out.split()) <= 20


def test_a_cut_that_would_land_inside_a_fenced_example_drops_it_instead_of_leaving_it_open():
    from app.engine_quiz import _trim

    # the cut (first 20 words) lands inside the fence; a naive split would leave one opening ``` with no closing one,
    # which rich.ts's OPEN_FENCE_RE then renders as a code box swallowing the rest of the (truncated) reply
    text = "Here is how it looks in practice. " + "word " * 15 + "```\nan example that runs on for a very long time\n```" + " more words after it. " * 10
    out = _trim(text, 20)
    assert out.count("```") % 2 == 0, "never leave an unclosed fence"


def test_for_you_lesson_is_written_by_the_tutor_and_stores_no_text(client, engine):
    sid, h = _study(client)
    r = client.post(f"/v1/sessions/{sid}/lesson", headers=h)
    assert r.status_code == 200
    j = r.json()
    assert j["text"] and j["topic"]
    ev = [e for e in engine.store.list_events(sid) if e.event_type == EventType.TUTOR]
    assert len(ev) == 1 and ev[0].payload["lesson"] is True
    assert j["text"] not in json.dumps(ev[0].payload)
    assert not engine.store.list_turns(sid), "no chat turn is read or written"


def test_for_you_lesson_prefers_a_tactic_the_person_missed_and_varies(client, engine):
    import random

    sid, h = _study(client)
    engine._rng = random.Random(7)  # deterministic tactic choice for the live round, like test_quiz.py's _session()
    rnd = client.post(f"/v1/sessions/{sid}/quiz/round", headers=h).json()
    wrong = next(o for o in rnd["options"])  # any option is wrong until proven right; the real tactic stays secret
    ans = client.post(f"/v1/sessions/{sid}/quiz/answer", headers=h, json={"round_id": rnd["round_id"], "guess": wrong}).json()
    if ans["correct"]:  # guessed right by chance: answer a fresh round with a guaranteed-wrong option instead
        rnd = client.post(f"/v1/sessions/{sid}/quiz/round", headers=h).json()
        wrong = next(o for o in rnd["options"] if o != ans["answer"])
        ans = client.post(f"/v1/sessions/{sid}/quiz/answer", headers=h, json={"round_id": rnd["round_id"], "guess": wrong}).json()
    assert not ans["correct"]
    first = client.post(f"/v1/sessions/{sid}/lesson", headers=h).json()
    assert first["topic"] == ans["answer"]
    second = client.post(f"/v1/sessions/{sid}/lesson", headers=h).json()
    assert second["topic"] != first["topic"]


def test_for_you_lesson_needs_a_session(client):
    assert client.post("/v1/sessions/nope/lesson").status_code in (401, 403, 404)


def test_the_tutor_prompt_limits_fenced_blocks_to_code_and_keeps_them_closed():
    prompt = (ROOT / "prompts" / "tutor.md").read_text()
    assert "fenced" in prompt and "three backticks" in prompt
    assert "only for genuine code or technical syntax" in prompt
    assert "Always close the fence" in prompt
    assert "worked example" not in prompt and "verbatim example" not in prompt and "multi-line illustration" not in prompt
