"""The arcade kit: every game module found automatically keeps the same contract."""

from __future__ import annotations

from pathlib import Path

import pytest
from app import games
from app.providers import FakeProvider
from conftest import create_app_for_tests
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("gid", games.GAMES)
def test_every_game_has_a_name_an_honest_cheat_line_and_sane_numbers(gid):
    s = games.SPECS[gid]
    assert s.id == gid and s.name and len(s.how_it_cheated) > 30 and s.rounds_to_win >= 1
    p = games.director_params(gid, 1.0, [])
    assert 0 < p["cheat"] <= 0.8 and p["cheat"] - p["decay"] * 12 <= 0  # always winnable: grit wears the odds to zero


@pytest.mark.parametrize("gid", [g for g in games.GAMES if games.uses_model(g)])
def test_every_model_game_has_a_prompt_snippet_and_a_fake_whose_moves_survive_clean(gid):
    s = games.SPECS[gid]
    assert (ROOT / "prompts" / "games" / f"{gid}.md").is_file(), f"prompts/games/{gid}.md is missing"
    assert s.fake is not None
    out = games.clean_move(gid, s.fake({}), {})
    assert isinstance(out, dict) and "line" in out
    assert games.clean_move(gid, {"nonsense": True}, {})  # junk never raises


def test_the_list_says_how_every_game_cheats(store):
    client = TestClient(create_app_for_tests(store, FakeProvider()))
    listed = {g["id"]: g for g in client.get("/v1/games").json()["games"]}
    assert set(listed) == set(games.GAMES)
    assert all(g["how_it_cheated"] == games.HOW_IT_CHEATED[k] for k, g in listed.items())


def test_a_code_only_game_never_calls_the_model(store, monkeypatch):
    spec = games.GameSpec(id="codeonly", name="Code only", how_it_cheated="It does not need a model to cheat at all, only code.")
    monkeypatch.setitem(games.SPECS, "codeonly", spec)
    monkeypatch.setattr(games, "GAMES", (*games.GAMES, "codeonly"))
    p = FakeProvider()
    client = TestClient(create_app_for_tests(store, p))
    a = client.post("/v1/arcade").json()
    r = client.post(f"/v1/sessions/{a['session_id']}/games/codeonly/move", json={}, headers={"Authorization": f"Bearer {a['token']}"})
    assert r.json() == {"source": "code"} and "play_game" not in p.calls


def test_retired_games_still_read_in_old_reveals():
    assert "trail" not in games.GAMES and games.NAMES["trail"] == "Trail" and games.HOW_IT_CHEATED["trail"]
