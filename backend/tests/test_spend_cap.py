"""The site-wide daily spending cap (owner, 2026-11-21: "For there to be a demo... I need to have an account").

At the cap nothing new starts (chats, tutor, quiz, Analyse, nudges); a chat already running may finish, so "stop" and distress
messages still get their replies; at twice the cap messages stop too; Exit and the reveal always work; the master code is never
stopped. Every priced model call is counted."""

from datetime import UTC, datetime, timedelta

from app import clock, spend
from app.bedrock_client import BedrockProvider
from app.engine import Engine
from app.main import create_app
from app.providers import FakeProvider
from app.store import InMemoryStore, hash_code
from conftest import PEPPER, make_settings
from fastapi.testclient import TestClient
from test_bedrock_adapter import PROMPTS, StubRuntime, resp

CONSENT = {"consent": True, "age_confirmed": True, "understood_ai_role": True}
CHAT = "Sam: everyone is going, it's today only\nAlex: ok"
PASS, MASTER = "RIEN-TEST-PASS", "RIEN-MAST-ER22"


def _app(cap=1.0):
    st = InMemoryStore()
    st.add_pass(hash_code(PASS, PEPPER), "pass")
    st.add_pass(hash_code(MASTER, PEPPER), "master")
    return TestClient(create_app(make_settings(daily_cap_usd=cap), st, FakeProvider())), st


def _spent(st, usd):
    st.add_spend(spend.today(), spend.micros(usd))


def _study(c, code=PASS):
    j = c.post("/v1/study", json={"code": code}).json()
    return j["session_id"], {"Authorization": f"Bearer {j['token']}"}


def _chat(c, code=PASS):
    sid = c.post("/v1/sessions").json()["session_id"]
    r = c.post(f"/v1/sessions/{sid}/consent", json={"participant_code": code, **CONSENT})
    return sid, r


def test_under_the_cap_everything_works():
    c, st = _app()
    _spent(st, 0.99)
    a, h = _study(c)
    assert c.post(f"/v1/sessions/{a}/analyse", json={"text": CHAT}, headers=h).status_code == 202
    assert _chat(c)[1].status_code == 200


def test_at_the_cap_nothing_new_starts_and_it_says_why():
    c, st = _app()
    a, h = _study(c)  # opening Study costs nothing, so it still opens
    _spent(st, 1.0)
    for path, body in ((f"/v1/sessions/{a}/analyse", {"text": CHAT}),
                       (f"/v1/sessions/{a}/tutor", {"text": "how does urgency work?", "history": []}),
                       (f"/v1/sessions/{a}/quiz/round", {})):
        r = c.post(path, json=body, headers=h)
        assert r.status_code == 503 and r.json()["error"]["code"] == "resting", path
        assert "midnight UTC" in r.json()["error"]["message"]
    assert _chat(c)[1].json()["error"]["code"] == "resting"


def test_a_running_chat_may_finish_until_the_hard_ceiling_and_exit_always_works():
    c, st = _app()
    sid, r = _chat(c)
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    _spent(st, 1.5)  # over the cap, under twice the cap
    assert c.post(f"/v1/sessions/{sid}/messages", json={"text": "I want to stop"}, headers=h).status_code == 200
    _spent(st, 0.5)  # now at twice the cap
    r = c.post(f"/v1/sessions/{sid}/messages", json={"text": "hello?"}, headers=h)
    assert r.status_code == 503 and r.json()["error"]["code"] == "resting"
    assert c.post(f"/v1/sessions/{sid}/exit", headers=h).status_code == 200
    assert c.get(f"/v1/sessions/{sid}/reveal", headers=h).status_code == 200


def test_the_master_code_is_never_stopped():
    c, st = _app()
    _spent(st, 10.0)
    a, h = _study(c, MASTER)
    assert c.post(f"/v1/sessions/{a}/analyse", json={"text": CHAT}, headers=h).status_code == 202
    sid, r = _chat(c, MASTER)
    assert r.status_code == 200
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert c.post(f"/v1/sessions/{sid}/messages", json={"text": "hi"}, headers=h).status_code == 200


def test_no_nudge_at_the_cap():
    c, st = _app()
    sid, r = _chat(c)
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    c.post(f"/v1/sessions/{sid}/messages", json={"text": "hmm"}, headers=h)
    _spent(st, 1.0)
    assert c.post(f"/v1/sessions/{sid}/nudge", headers=h).json()["nudge"] is None


def test_it_resets_at_midnight_utc_and_no_cap_means_no_limit():
    c, st = _app()
    _spent(st, 5.0)
    assert _chat(c)[1].status_code == 503
    tomorrow = datetime.now(UTC) + timedelta(days=1)
    clock.set_now(lambda: tomorrow)
    assert _chat(c)[1].status_code == 200
    c2, st2 = _app(cap=0)
    _spent(st2, 1000.0)
    assert _chat(c2)[1].status_code == 200


def test_every_priced_model_call_is_counted_and_a_counting_failure_never_breaks_a_reply():
    s = make_settings(provider="bedrock", entity_model_id="entity-model", small_model_id="small-model", guardrail_id="gr-1",
                      guardrail_version="3", bedrock_region="us-east-1", daily_cap_usd=1.0,
                      model_prices={"small-model": {"input_per_1k": 0.001, "output_per_1k": 0.002}})
    st = InMemoryStore()
    p = BedrockProvider(s, runtime_client=StubRuntime([resp('{"a": 1}', tin=1000, tout=1000)] * 3), prompts_dir=PROMPTS)
    Engine(s, st, p)
    p._usage("small-model", "x", resp("", tin=1000, tout=1000), 0.0)  # $0.001 + $0.002
    assert st.get_spend(spend.today()) == 3000
    p._usage("unpriced-model", "x", resp("", tin=1000, tout=1000), 0.0)  # no price: nothing to count
    assert st.get_spend(spend.today()) == 3000

    def boom(_):
        raise RuntimeError("table down")
    p.on_cost = boom
    assert p._usage("small-model", "x", resp("", tin=10, tout=10), 0.0).estimated_cost_usd > 0
