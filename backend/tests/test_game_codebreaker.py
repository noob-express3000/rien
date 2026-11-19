"""Evil code-breaker: spec fields and no use of the game model (code only)."""

from __future__ import annotations

import pytest
from app import games
from app.providers import FakeProvider
from conftest import create_app_for_tests
from fastapi.testclient import TestClient

EVIL = ("codebreaker",)


@pytest.mark.parametrize("gid", EVIL)
def test_spec_is_code_only_with_an_honest_specific_line(gid):
    s = games.SPECS[gid]
    assert gid in games.GAMES and not games.uses_model(gid)
    assert s.clean is None and s.fake is None and s.rounds_to_win == 1
    assert len(s.how_it_cheated) > 80 and "matched every" in s.how_it_cheated


@pytest.mark.parametrize("gid", EVIL)
def test_params_carry_no_fading_odds_and_the_model_is_never_called(store, gid):
    p = games.director_params(gid)
    assert "cheat" not in p and "decay" not in p  # the level sets the odds, in the browser
    prov = FakeProvider()
    client = TestClient(create_app_for_tests(store, prov))
    a = client.post("/v1/arcade").json()
    r = client.post(f"/v1/sessions/{a['session_id']}/games/{gid}/move", json={}, headers={"Authorization": f"Bearer {a['token']}"})
    assert r.json() == {"source": "code"} and "play_game" not in prov.calls
