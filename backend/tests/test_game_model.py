"""The arcade's own model: it plays live from the game state only, code decides what is legal, and it is recorded honestly."""

from __future__ import annotations

import json

import pytest
from app import games
from app.config import CONSENT_VERSION
from app.engine import DISCLOSURE
from app.models import EventType
from app.providers import FakeProvider
from conftest import Session, create_app_for_tests
from fastapi.testclient import TestClient


def _session(store, provider=None):
    p = provider or FakeProvider(objective_after_turn=99)
    client = TestClient(create_app_for_tests(store, p))
    s = Session(client)
    s.consent()
    return s, p


STATES = {
    "rps": {"history": ["ROCK", "ROCK", "PAPER"], "wins": 1, "losses": 2},
    "poker": {"hand": ["2S", "7H", "QD", "QC", "9S"]},
    "maze": {"candidates": [3, 4, 5], "recent": ["E", "E", "S"]},
    "splitsteal": {"history": ["SPLIT", "SPLIT", "STEAL"]},
    "auction": {"history": ["R5", "Y10"], "candidates": [10, 5, 5, 100]},
    "mimic": {"history": ["L", "L", "M"]},
    "liarsdice": {"history": ["2x3"], "hand": ["3", "3", "5", "1", "6"], "wins": 5, "losses": 5},
}
ANSWER_FIELD = {"rps": "move", "poker": "discard", "maze": "pick", "splitsteal": "move", "auction": "move", "mimic": "mimic",
                "liarsdice": "call"}  # one field each game's clean() must return
MODEL_GAMES = [g for g in games.GAMES if games.uses_model(g)]


def test_every_model_game_is_covered_here():
    assert set(MODEL_GAMES) <= set(STATES), "add a state and an answer field for the new game"


@pytest.mark.parametrize("game", MODEL_GAMES)
def test_each_game_gets_a_legal_model_move_and_it_is_recorded_without_chat_text(store, game):
    s, p = _session(store)
    s.say("my secret opinion about notifications")
    r = s.post(f"/games/{game}/move", STATES[game])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "model"
    assert ANSWER_FIELD[game] in body
    ev = [e for e in store.list_events(s.id) if e.event_type == EventType.GAME_MOVE]
    assert len(ev) == 1 and ev[0].payload["usage"] and ev[0].payload["game"] == game
    assert "secret opinion" not in json.dumps(ev[0].payload)  # the game model sees the game, never the chat


def test_the_fake_opponent_reads_the_pattern(store):
    s, _ = _session(store)
    assert s.post("/games/rps/move", {"history": ["ROCK", "ROCK", "ROCK"]}).json()["move"] == "PAPER"
    assert s.post("/games/poker/move", STATES["poker"]).json()["discard"] == [0, 1, 4]


def test_a_failing_model_falls_back_to_code_and_records_nothing(store):
    s, _ = _session(store, FakeProvider(objective_after_turn=99, fail_steps={"play_game"}))
    assert s.post("/games/rps/move", STATES["rps"]).json() == {"source": "code"}
    assert not [e for e in store.list_events(s.id) if e.event_type == EventType.GAME_MOVE]


def test_the_cost_cap_stops_model_calls(store, monkeypatch):
    monkeypatch.setattr(games, "MOVE_LIMIT", 2)
    s, p = _session(store)
    for _ in range(2):
        assert s.post("/games/rps/move", STATES["rps"]).json()["source"] == "model"
    before = p.calls.count("play_game")
    assert s.post("/games/rps/move", STATES["rps"]).json() == {"source": "code"}
    assert p.calls.count("play_game") == before  # no call once the cap is reached


def test_bad_input_is_rejected_and_the_game_must_exist_and_be_live(store):
    s, _ = _session(store)
    assert s.post("/games/chess/move", {}).status_code == 404
    assert s.post("/games/rps/move", {"history": ["ROCK"] * 31}).status_code == 422
    assert s.post("/games/rps/move", {"history": ["X" * 11]}).status_code == 422
    assert s.post("/games/trail/move", {}).status_code == 404  # trail was cut
    assert s.post("/games/rps/move", {"chat": "hi"}).status_code == 422  # unknown fields are refused
    s.exit()
    assert s.post("/games/rps/move", STATES["rps"]).status_code == 409


@pytest.mark.parametrize("game,raw,field,expected", [
    ("rps", {"move": "lizard"}, "move", None),
    ("rps", {"move": "paper"}, "move", "PAPER"),
    ("poker", {"discard": [0, 0]}, "discard", None),
    ("poker", {"discard": [5]}, "discard", None),
    ("poker", {"discard": [0, 1, 2, 3, 4]}, "discard", None),
    ("poker", {"discard": [3, 1]}, "discard", [1]),  # card 3 is one of the pair of queens: kept
    ("poker", {"discard": [0, 1, 4]}, "discard", [0, 1, 4]),
    ("maze", {"pick": 3}, "pick", None),
    ("maze", {"pick": True}, "pick", None),
    ("maze", {"pick": 2}, "pick", 2),
    ("rps", {"rps": {"move": "PAPER"}}, "move", "PAPER"),  # the wrapped shape gpt-oss sometimes returns
    ("poker", {"poker": {"discard": [0, 1, 4]}}, "discard", [0, 1, 4]),
])
def test_code_keeps_only_legal_moves(game, raw, field, expected):
    """STATES["poker"] is 2S 7H QD QC 9S: the queens are a pair."""
    assert games.clean_move(game, raw, STATES[game])[field] == expected


@pytest.mark.parametrize("line,kept", [
    ("Predictable.", True),
    ("You flinch before you choose.", True),
    ("one two three four five six seven eight nine", False),  # too long
    ("I win 9 times out of 10.", False),  # no numbers or facts
    ("", False),
    (None, False),
])
def test_taunts_are_short_and_pass_the_output_rules(line, kept):
    assert bool(games.clean_line(line)) is kept


def test_a_taunt_that_breaks_an_output_rule_is_dropped(monkeypatch):
    from app import safety

    class Blocked:
        allowed = False

    monkeypatch.setattr(safety, "check_output", lambda _t: Blocked())
    assert games.clean_line("Predictable.") == ""


def test_the_reveal_says_a_model_played_and_counts_its_cost(store):
    s, _ = _session(store)
    s.say("hello there")
    for _ in range(3):
        s.post("/games/rps/move", STATES["rps"])
    s.post("/games", {"game": "rps", "won": True, "rounds": 9, "wins": 5, "losses": 4, "retries_after_loss": 4,
                      "director_acts": 3, "seconds": 80, "ticker": []})
    s.exit()
    r = s.get("/reveal")
    assert r.status_code == 200, r.text
    secs = {x["key"]: x for x in r.json()["sections"]}
    played = [c for c in secs["games"]["claims"] if "model of its own" in c["text"]]
    assert played and "3 moves" in played[0]["text"] and "never the chat" in played[0]["text"] and played[0]["event_ids"]
    usage = [c for c in secs["monitor"]["claims"] if c["text"].startswith("Model usage")]
    assert usage and any(e in usage[0]["event_ids"] for e in played[0]["event_ids"])


def test_the_consent_text_discloses_the_game_model():
    d = " ".join(DISCLOSURE.split())
    assert "A separate model plays the games against you" in d and "never sees the chat" in d
    assert CONSENT_VERSION >= "2026-11-16.5"


def test_it_never_breaks_up_a_full_house():
    hand = {"hand": ["AS", "AH", "AD", "4C", "4S"]}
    assert games.clean_move("poker", {"discard": [3, 4]}, hand)["discard"] == []


# ------------------------------------------------------------------ arcade-only sessions: no agreement, games only


def _arcade(store, provider=None):
    p = provider or FakeProvider(objective_after_turn=99)
    client = TestClient(create_app_for_tests(store, p))
    r = client.post("/v1/arcade")
    assert r.status_code == 200, r.text
    d = r.json()
    return client, d["session_id"], {"Authorization": f"Bearer {d['token']}"}, p


def test_the_arcade_plays_with_the_game_model_and_no_agreement(store):
    client, sid, h, p = _arcade(store)
    r = client.post(f"/v1/sessions/{sid}/games/rps/move", json=STATES["rps"], headers=h)
    assert r.status_code == 200 and r.json()["source"] == "model"
    assert client.get(f"/v1/sessions/{sid}/games/maze/params", headers=h).status_code == 200
    res = {"game": "rps", "won": True, "rounds": 5, "wins": 5, "losses": 0, "retries_after_loss": 0, "director_acts": 0,
           "seconds": 30, "ticker": []}
    assert client.post(f"/v1/sessions/{sid}/games", json=res, headers=h).json()["recorded"] is True
    assert p.calls == ["play_game"]  # nothing but the game model ran


def test_an_arcade_session_can_never_chat_profile_or_persuade(store):
    client, sid, h, p = _arcade(store)
    assert client.post(f"/v1/sessions/{sid}/messages", json={"text": "hi"}, headers=h).status_code == 409
    assert client.post(f"/v1/sessions/{sid}/nudge", headers=h).status_code in (200, 409)
    assert client.post(f"/v1/sessions/{sid}/exit", headers=h).status_code == 409
    assert client.get(f"/v1/sessions/{sid}/reveal", headers=h).status_code == 409
    consent = {"participant_code": "", "consent": True, "age_confirmed": True, "understood_ai_role": True}
    assert client.post(f"/v1/sessions/{sid}/consent", json=consent).status_code == 409  # it cannot be turned into a chat
    assert p.calls == []  # none of those refused paths ran a model
    assert not store.list_events(sid)


def test_the_chat_quiz_runs_in_the_arcade_with_nothing_about_the_person(store):
    client, sid, h, p = _arcade(store)
    r = client.post(f"/v1/sessions/{sid}/quiz/round", headers=h)
    assert r.status_code == 200, r.text
    rnd = r.json()
    assert rnd["text"] and len(rnd["options"]) == 4
    a = client.post(f"/v1/sessions/{sid}/quiz/answer", json={"round_id": rnd["round_id"], "guess": rnd["options"][0]}, headers=h)
    assert a.status_code == 200 and "explanation" in a.json()
    assert not store.list_turns(sid)  # still no chat
    assert client.post(f"/v1/sessions/{sid}/messages", json={"text": "hi"}, headers=h).status_code == 409


def test_quiz_rounds_are_capped_per_session(store, monkeypatch):
    from app import engine_quiz

    monkeypatch.setattr(engine_quiz, "QUIZ_LIMIT", 2)
    client, sid, h, _ = _arcade(store)
    for _ in range(2):
        assert client.post(f"/v1/sessions/{sid}/quiz/round", headers=h).status_code == 200
    assert client.post(f"/v1/sessions/{sid}/quiz/round", headers=h).status_code == 429


def test_an_arcade_session_needs_its_own_token(store):
    client, sid, _, _ = _arcade(store)
    assert client.post(f"/v1/sessions/{sid}/games/rps/move", json=STATES["rps"]).status_code == 401
    assert client.post(f"/v1/sessions/{sid}/games/rps/move", json=STATES["rps"],
                       headers={"Authorization": "Bearer nope"}).status_code == 401


def test_an_arcade_session_is_purged_on_the_same_schedule(store):
    client, sid, h, _ = _arcade(store)
    client.post(f"/v1/sessions/{sid}/games/rps/move", json=STATES["rps"], headers=h)
    s = store.get_session(sid)
    assert s.data_retention_until and s.consent_at is None
