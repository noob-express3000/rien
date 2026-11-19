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


def test_the_server_sends_no_fading_odds_the_level_decides_and_only_the_maze_plays_fair():
    for g in games.GAMES:
        p = games.director_params(g)
        assert "cheat" not in p and "decay" not in p, "the odds come from the level, in the browser, and never fade"
        assert p["rounds_to_win"] >= 1
    assert games.FAIR["maze"] and not any(games.FAIR[g] for g in games.GAMES if g != "maze"), "only the maze plays fair"
    assert not any("fell by a fixed step" in t or "the less often it did" in t for t in games.HOW_IT_CHEATED.values())


def test_params_and_results_are_recorded_and_unknown_games_rejected(store):
    s = _session(store)
    assert s.get("/games/rps/params").json()["rounds_to_win"] >= 1
    assert s.get("/games/chess/params").status_code == 404
    assert s.post("/games", _result()).json()["recorded"] is True
    assert s.post("/games", _result(game="chess")).status_code == 404
    assert s.post("/games", _result(wins=999)).status_code == 422  # bounded input
    assert s.post("/games", _result(level=6)).status_code == 422
    assert s.post("/games", _result(odds=1.5)).status_code == 422
    assert s.post("/games", _result(level=3, odds=0.62)).json()["recorded"] is True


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


def test_the_reveal_names_the_level_and_the_odds_and_never_says_the_cheating_faded(store):
    s = _session(store)
    s.say("hello there")
    s.post("/games", _result(game="poker", won=False, level=4, odds=0.95, director_acts=6))
    s.exit()
    secs = {x["key"]: x for x in s.get("/reveal").json()["sections"]}
    text = " ".join(c["text"] for c in secs["games"]["claims"])
    assert "Level 4 of 5" in text and "up to 95%" in text and "more while you were ahead" in text
    assert "never let up" in secs["games"]["intro"] and "always winnable" not in secs["games"]["intro"]
