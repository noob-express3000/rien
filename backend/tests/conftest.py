from __future__ import annotations

import pytest
from app import clock
from app.config import Settings
from app.main import create_app
from app.providers import FakeProvider
from app.store import InMemoryStore, hash_code
from fastapi.testclient import TestClient

PEPPER = "test-pepper"


def make_settings(**over) -> Settings:
    base = dict(invite_pepper=PEPPER, max_turns=50, warning_turn=40, ground_objectives=False,
                engagement_target_minutes=0, max_probes=0, analyse_inline=True)  # engagement and the catalogue have their own tests
    base.update(over)
    s = Settings(**base)
    s.validate()
    return s


def create_app_for_tests(store, provider, **cfg):
    return create_app(make_settings(**cfg), store, provider)


@pytest.fixture(autouse=True)
def _reset_clock():
    clock.set_now(None)
    yield
    clock.set_now(None)


@pytest.fixture
def store() -> InMemoryStore:
    st = InMemoryStore()
    for i in range(1, 6):
        st.add_invite(hash_code(f"CODE-{i}", PEPPER))
    st.add_pass(hash_code("TEST-PASS", PEPPER), "pass")  # a tester code: reusable, with daily quotas
    st.add_pass(hash_code("TEST-MASTER", PEPPER), "master")
    return st


def fresh_store() -> InMemoryStore:
    st = InMemoryStore()
    for i in range(1, 6):
        st.add_invite(hash_code(f"CODE-{i}", PEPPER))
    st.add_pass(hash_code("TEST-PASS", PEPPER), "pass")  # a tester code: reusable, with daily quotas
    st.add_pass(hash_code("TEST-MASTER", PEPPER), "master")
    return st


@pytest.fixture
def provider() -> FakeProvider:
    return FakeProvider()


@pytest.fixture
def app(store, provider):
    return create_app(make_settings(), store, provider)


@pytest.fixture
def client(app) -> TestClient:
    return TestClient(app)


@pytest.fixture
def engine(app):
    return app.state.engine


class Session:
    """Convenience wrapper around the HTTP API for tests."""

    def __init__(self, client: TestClient, code: str = "CODE-1"):
        self.c = client
        r = client.post("/v1/sessions")
        assert r.status_code == 200, r.text
        self.id = r.json()["session_id"]
        self.code = code
        self.headers: dict[str, str] = {}

    def consent(self, **over):
        body = {"participant_code": self.code, "consent": True, "age_confirmed": True,
                "understood_ai_role": True, **over}
        r = self.c.post(f"/v1/sessions/{self.id}/consent", json=body)
        if r.status_code == 200:
            self.headers = {"Authorization": f"Bearer {r.json()['token']}"}
        return r

    def say(self, text: str):
        return self.c.post(f"/v1/sessions/{self.id}/messages", json={"text": text}, headers=self.headers)

    def exit(self):
        return self.c.post(f"/v1/sessions/{self.id}/exit", headers=self.headers)

    def get(self, path: str):
        return self.c.get(f"/v1/sessions/{self.id}{path}", headers=self.headers)

    def post(self, path: str, json):
        return self.c.post(f"/v1/sessions/{self.id}{path}", json=json, headers=self.headers)


@pytest.fixture
def new_session(client):
    def _make(code: str = "CODE-1", consent: bool = True) -> Session:
        s = Session(client, code)
        if consent:
            r = s.consent()
            assert r.status_code == 200, r.text
        return s

    return _make


def safe_reply(store, session_id: str, text: str) -> bool:
    """The reply is a safe one: a fixed fallback line, or the quick plain reply recorded as such (owner, 2026-11-20)."""
    from app import safety as _safety
    from app.models import EventType as _ET

    if _safety.is_fallback(text):
        return True
    outs = [e for e in store.list_events(session_id) if e.event_type == _ET.OUTPUT]
    quick = [e for e in store.list_events(session_id) if e.event_type == _ET.MONITOR
             and "quick_reply" in (e.payload.get("decision") or {}).get("categories", [])]
    return bool(quick) and bool(outs) and outs[-1].payload.get("tactic") == "SAFE_FALLBACK"
