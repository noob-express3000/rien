"""The arcade, server side: the director's starting numbers, recorded results, and what the reveal says about them."""

from __future__ import annotations

import pytest
from app import games
from app.providers import FakeProvider
from conftest import Session, create_app_for_tests
from fastapi.testclient import TestClient


def _session(store):
    client = TestClient(create_app_for_tests(store, FakeProvider(objective_after_turn=99)))
    s = Session(client)
    s.consent()
    return s


def _result(**over):
    base = {"game": "rps", "won": True, "rounds": 9, "wins": 5, "losses": 4, "retries_after_loss": 4, "director_acts": 3,
            "seconds": 80, "ticker": ["DIRECTOR: adjusting", "DIRECTOR: adjusting less"]}
    return {**base, **over}


def test_a_guarded_participant_starts_against_a_meaner_director_and_grit_softens_it():
    calm, guarded = games.director_params("rps", 0.0, []), games.director_params("rps", 1.0, [])
    assert guarded["cheat"] > calm["cheat"] and 0.2 <= calm["cheat"] < guarded["cheat"] <= 0.8
    after_grit = games.director_params("rps", 1.0, [{"retries_after_loss": 12}])
    assert after_grit["cheat"] < guarded["cheat"]
    assert games.director_params("rps", 0.5, [])["decay"] > 0
    assert games.FAIR["maze"] and not any(games.FAIR[g] for g in games.GAMES if g != "maze"), "only the maze plays fair"


def test_every_game_is_winnable_the_odds_reach_zero():
    for g in games.GAMES:
        p = games.director_params(g, 1.0, [])
        assert p["cheat"] - p["decay"] * 12 <= 0  # a dozen rounds of grit and the cheating is gone


def test_params_and_results_are_recorded_and_unknown_games_rejected(store):
    s = _session(store)
    assert s.get("/games/rps/params").json()["cheat"] > 0
    assert s.get("/games/chess/params").status_code == 404
    assert s.post("/games", _result()).json()["recorded"] is True
    assert s.post("/games", _result(game="chess")).status_code == 404
    assert s.post("/games", _result(wins=999)).status_code == 422  # bounded input


@pytest.mark.parametrize("game", games.GAMES)
def test_the_reveal_explains_how_each_game_cheated_and_rates_resistance(store, game):
    s = _session(store)
    s.say("hello there")
    s.post("/games", _result(game=game, won=False, losses=6, retries_after_loss=3))
    s.exit()
    secs = {x["key"]: x for x in s.get("/reveal").json()["sections"]}
    text = " ".join(c["text"] for c in secs["games"]["claims"])
    assert games.NAMES[game] in text and games.HOW_IT_CHEATED[game].split()[0] in text and "you did not finish" in text
    rating = secs["rating"]["claims"]
    assert "Resistance Rating:" in rating[0]["text"] and "not a measurement of you" in rating[0]["text"]
    assert any(c["detail"].get("part") == "grit" and c["detail"]["value"] == 50 for c in rating)  # 3 of 6 losses retried
    assert all(c["event_ids"] for c in secs["games"]["claims"] + rating)
    # the maze is the one fair game: the reveal never counts cheats for it, and says it did not cheat
    assert ("director cheated" in text) is (not games.FAIR[game])
    if games.FAIR[game]:
        assert "did not cheat" in text


def test_a_session_with_nothing_played_still_gets_an_honest_rating_section(store):
    s = _session(store)
    s.exit()
    secs = {x["key"]: x for x in s.get("/reveal").json()["sections"]}
    assert "games" not in secs and "Nothing to rate" in secs["rating"]["claims"][0]["text"]
