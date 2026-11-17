"""riensays: a code-only game (no game model), with an honest cheat line."""

from __future__ import annotations

from app import games
from app.providers import FakeProvider
from conftest import create_app_for_tests
from fastapi.testclient import TestClient


def test_spec_is_code_only_and_specific():
    s = games.SPECS["riensays"]
    assert s.clean is None and s.fake is None and not games.uses_model("riensays")
    assert s.rounds_to_win >= 1 and len(s.how_it_cheated) > 80 and s.name
    assert games.HOW_IT_CHEATED["riensays"] == s.how_it_cheated and games.NAMES["riensays"] == s.name


def test_it_never_calls_the_model(store):
    p = FakeProvider()
    client = TestClient(create_app_for_tests(store, p))
    a = client.post("/v1/arcade").json()
    r = client.post(f"/v1/sessions/{a['session_id']}/games/riensays/move", json={}, headers={"Authorization": f"Bearer {a['token']}"})
    assert r.json() == {"source": "code"} and "play_game" not in p.calls
