"""Invite codes (owner, 2026-11-21): entered at the end of the agreement, they open everything. One master code with no limits;
tester codes that never expire but have daily quotas, so a leaked code cannot drain the budget. No names on codes."""

from datetime import UTC, datetime, timedelta

from app import clock, invites
from app.main import create_app
from app.providers import FakeProvider
from app.store import InMemoryStore, hash_code
from conftest import PEPPER, make_settings
from fastapi.testclient import TestClient

CONSENT = {"consent": True, "age_confirmed": True, "understood_ai_role": True}
CHAT = "Sam: everyone is going, it's today only\nAlex: ok"


def _app(quota=None, store=None):
    st = store or InMemoryStore()
    st.add_pass(hash_code("RIEN-TEST-PASS", PEPPER), "pass")
    st.add_pass(hash_code("RIEN-MAST-ER22", PEPPER), "master")
    st.add_invite(hash_code("ONCE-1", PEPPER))
    over = {"invite_quota": quota} if quota else {}
    return TestClient(create_app(make_settings(**over), st, FakeProvider())), st


def _study(c, code):
    r = c.post("/v1/study", json={"code": code})
    assert r.status_code == 200, r.text
    j = r.json()
    return j["session_id"], {"Authorization": f"Bearer {j['token']}"}


def _chat(c, code):
    sid = c.post("/v1/sessions").json()["session_id"]
    return c.post(f"/v1/sessions/{sid}/consent", json={"participant_code": code, **CONSENT})


def test_nothing_that_reaches_a_model_opens_without_a_code():
    c, _ = _app()
    assert c.post("/v1/study").status_code == 403
    assert c.post("/v1/study", json={"code": "nope-nope"}).status_code == 403
    assert _chat(c, "").status_code == 403 and _chat(c, "wrong-code").status_code == 403
    assert c.get("/v1/eula").json()["invite_required"] is True


def test_access_checks_a_code_without_counting_it_and_accepts_it_however_it_is_typed():
    c, st = _app()
    for typed in ("RIEN-TEST-PASS", "rien test pass", "  rientestpass ", "Rien-Test-Pass"):
        assert c.post("/v1/access", json={"code": typed}).status_code == 200, typed
    assert c.post("/v1/access", json={"code": "RIEN-TEST-PASX"}).json()["error"]["code"] == "invalid_code"
    assert not st._uses  # checking a code counts nothing


def test_a_tester_code_is_reusable_but_stops_at_its_daily_quota_across_sessions_and_resets_next_day():
    c, _ = _app(quota={"chat": 2, "tutor": 40, "quiz": 40, "analyse": 3})
    a, ha = _study(c, "RIEN-TEST-PASS")
    b, hb = _study(c, "rien test pass")  # another browser, same code
    assert [c.post(f"/v1/sessions/{a}/analyse", json={"text": CHAT}, headers=ha).status_code for _ in range(2)] == [202, 202]
    assert c.post(f"/v1/sessions/{b}/analyse", json={"text": CHAT}, headers=hb).status_code == 202
    r = c.post(f"/v1/sessions/{b}/analyse", json={"text": CHAT}, headers=hb)
    assert r.status_code == 429 and r.json()["error"]["code"] == "code_quota" and "midnight UTC" in r.json()["error"]["message"]
    assert [_chat(c, "RIEN-TEST-PASS").status_code for _ in range(3)] == [200, 200, 429]
    tomorrow = datetime.now(UTC) + timedelta(days=1)
    clock.set_now(lambda: tomorrow)
    assert c.post(f"/v1/sessions/{b}/analyse", json={"text": CHAT}, headers=hb).status_code == 202
    assert _chat(c, "RIEN-TEST-PASS").status_code == 200


def test_a_bad_request_does_not_use_up_quota():
    c, st = _app(quota={"chat": 1, "tutor": 40, "quiz": 40, "analyse": 1})
    a, h = _study(c, "RIEN-TEST-PASS")
    assert c.post(f"/v1/sessions/{a}/analyse", json={"text": "x" * 200_001}, headers=h).status_code == 413
    assert c.post(f"/v1/sessions/{a}/analyse", json={"text": CHAT}, headers=h).status_code == 202
    sid = c.post("/v1/sessions").json()["session_id"]
    assert c.post(f"/v1/sessions/{sid}/consent", json={"participant_code": "RIEN-TEST-PASS", "consent": False,
                                                       "age_confirmed": True, "understood_ai_role": True}).status_code == 422
    assert _chat(c, "RIEN-TEST-PASS").status_code == 200


def test_the_master_code_has_no_quota():
    c, st = _app(quota={"chat": 1, "tutor": 1, "quiz": 1, "analyse": 1})
    a, h = _study(c, "RIEN-MAST-ER22")
    assert all(c.post(f"/v1/sessions/{a}/analyse", json={"text": CHAT}, headers=h).status_code == 202 for _ in range(4))
    assert all(_chat(c, "RIEN-MAST-ER22").status_code == 200 for _ in range(3))
    assert not st._uses


def test_tutor_and_quiz_count_against_the_code_too():
    c, _ = _app(quota={"chat": 10, "tutor": 1, "quiz": 1, "analyse": 30})
    a, h = _study(c, "RIEN-TEST-PASS")
    assert c.post(f"/v1/sessions/{a}/tutor", json={"text": "how does urgency work?", "history": []}, headers=h).status_code == 200
    assert c.post(f"/v1/sessions/{a}/tutor", json={"text": "and anchoring?", "history": []}, headers=h).status_code == 429
    assert c.post(f"/v1/sessions/{a}/quiz/round", json={}, headers=h).status_code == 200
    assert c.post(f"/v1/sessions/{a}/quiz/round", json={}, headers=h).status_code == 429


def test_a_switched_off_code_stops_at_once_even_in_an_open_session():
    c, st = _app()
    a, h = _study(c, "RIEN-TEST-PASS")
    assert st.revoke_invite(hash_code("RIEN-TEST-PASS", PEPPER))
    r = c.post(f"/v1/sessions/{a}/analyse", json={"text": CHAT}, headers=h)
    assert r.status_code == 403 and "switched off" in r.json()["error"]["message"]
    assert c.post("/v1/access", json={"code": "RIEN-TEST-PASS"}).status_code == 403
    assert c.post("/v1/study", json={"code": "RIEN-TEST-PASS"}).status_code == 403


def test_older_one_time_codes_still_start_one_chat():
    c, _ = _app()
    assert c.post("/v1/access", json={"code": "ONCE-1"}).status_code == 200
    assert _chat(c, "ONCE-1").status_code == 200
    assert _chat(c, "ONCE-1").status_code == 403
    assert c.post("/v1/access", json={"code": "ONCE-1"}).status_code == 403


def test_the_raw_code_is_never_stored():
    c, st = _app()
    a, _ = _study(c, "RIEN-TEST-PASS")
    _chat(c, "RIEN-TEST-PASS")
    blob = repr(st.__dict__)
    assert "RIEN-TEST-PASS" not in blob and "TEST-PASS" not in blob


def test_new_codes_are_readable_and_canonical():
    seen = {invites.new_code() for _ in range(200)}
    assert len(seen) == 200
    for code in seen:
        assert code.startswith("RIEN-") and len(code) == 14 and not set(code[5:].replace("-", "")) & set("01OIL")
        assert invites.canonical(code.lower().replace("-", " ")) == code
    assert invites.canonical("abc-legacy_Code") == "abc-legacy_Code"  # older codes are used as typed


def test_open_mode_needs_no_code_and_counts_nothing():
    st = InMemoryStore()
    c = TestClient(create_app(make_settings(require_invite=False), st, FakeProvider()))
    j = c.post("/v1/study").json()
    h = {"Authorization": f"Bearer {j['token']}"}
    assert c.post(f"/v1/sessions/{j['session_id']}/analyse", json={"text": CHAT}, headers=h).status_code == 202
    assert not st._uses
