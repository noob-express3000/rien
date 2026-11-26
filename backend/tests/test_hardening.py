"""Retention promise, honest region disclosure, and the per-turn time budget."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

from app import clock, main, safety
from app.config import Settings
from app.main import create_app
from app.models import EventType, SessionStatus
from app.providers import FakeProvider
from conftest import Session, fresh_store, make_settings
from fastapi.testclient import TestClient

# ---------------------------------------------------------------- region disclosure


def _bedrock(entity: str, small: str) -> Settings:
    return Settings(provider="bedrock", invite_pepper="x", bedrock_region="eu-north-1",
                    entity_model_id=entity, small_model_id=small, guardrail_id="g", guardrail_version="1")


def test_region_label_discloses_cross_region_routing():
    eu = _bedrock("eu.amazon.nova-pro-v1:0", "eu.amazon.nova-lite-v1:0").model_region_label
    assert "the EU" in eu and "eu-north-1" in eu and "cross-region" in eu
    glob = _bedrock("global.anthropic.x", "eu.amazon.nova-lite-v1:0").model_region_label
    assert "worldwide" in glob  # the broadest routing wins
    local = _bedrock("amazon.nova-pro-v1:0", "amazon.nova-lite-v1:0").model_region_label
    assert local == "eu-north-1"
    assert Settings(invite_pepper="x").model_region_label == "none (fake provider)"


def test_region_label_reaches_the_consent_text():
    s = _bedrock("eu.amazon.nova-pro-v1:0", "eu.amazon.nova-lite-v1:0")
    app = create_app(s, fresh_store(), FakeProvider())
    disclosure = TestClient(app).post("/v1/sessions").json()["disclosure"]
    assert "AWS regions in the EU" in disclosure


# ---------------------------------------------------------------- retention


def _real_now() -> datetime:
    return datetime.now(UTC)


def test_purge_with_lead_deletes_before_the_promise_never_after(store, provider):
    app = create_app(make_settings(retention_hours=72), store, provider)
    s = Session(TestClient(app))
    s.consent()
    s.say("Maybe, I guess")
    eng = app.state.engine
    # 71h40m in: retention ends in 20 min. A 30-min schedule must delete it NOW (early, not late).
    clock.set_now(lambda: _real_now() + timedelta(hours=71, minutes=40))
    assert eng.purge_expired(lead=timedelta(minutes=10)) == []  # outside a 10-min lead
    assert eng.purge_expired(lead=timedelta(minutes=30)) == [s.id]
    assert store.list_turns(s.id) == [] and store.list_events(s.id) == []
    assert store.get_session(s.id).status == SessionStatus.DELETED


def test_lambda_scheduled_event_runs_the_purge(store, provider, monkeypatch):
    app = create_app(make_settings(retention_hours=1, purge_interval_minutes=30, warning_turn=40),
                     store, provider)
    s = Session(TestClient(app))
    s.consent()
    monkeypatch.setattr(main, "app", app)
    monkeypatch.setattr(main, "_handler", None)
    clock.set_now(lambda: _real_now() + timedelta(minutes=45))  # retention ends in 15 min
    out = main.handler({"source": "aws.events", "detail-type": "Scheduled Event", "detail": {}}, None)
    assert out == {"purged": 1}
    assert store.get_session(s.id).status == SessionStatus.DELETED


def test_non_scheduled_events_are_not_treated_as_purges():
    assert not main._is_scheduled_purge({"source": "evil", "detail-type": "Scheduled Event"})
    assert not main._is_scheduled_purge({"version": "2.0", "rawPath": "/"})


# ---------------------------------------------------------------- per-turn time budget


def test_exhausted_budget_makes_no_model_calls_and_degrades_safely(store):
    provider = FakeProvider()
    app = create_app(make_settings(turn_budget_seconds=0.0, min_call_seconds=1.0), store, provider)
    s = Session(TestClient(app))
    s.consent()
    r = s.say("I usually just scroll my phone")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ACTIVE" and safety.is_fallback(body["entity_text"])
    assert provider.calls == []  # nothing was started
    errs = [e.payload["step"] for e in store.list_events(s.id)
            if e.event_type == EventType.MONITOR and e.payload.get("stage") == "MODEL_ERROR"]
    assert errs == ["check_input"]  # guardrail unavailable -> fail closed; analysis never starts
    assert app.state.engine.verify(s.id) == []


def test_slow_model_mid_turn_skips_later_calls_instead_of_timing_out(store):
    class Slow(FakeProvider):
        def analyze(self, ctx):
            time.sleep(0.3)
            return super().analyze(ctx)

    provider = Slow(objective_after_turn=1)
    app = create_app(make_settings(turn_budget_seconds=0.5, min_call_seconds=0.3), store, provider)
    s = Session(TestClient(app))
    s.consent()
    t0 = time.monotonic()
    r = s.say("hello there").json()
    assert time.monotonic() - t0 < 2.0
    assert "analyze" in provider.calls and "write_response" not in provider.calls
    assert r["status"] == "ACTIVE" and r["entity_text"]
    # the next turn gets a fresh budget
    provider2_calls_before = len(provider.calls)
    s.say("ok")
    assert len(provider.calls) > provider2_calls_before


def test_default_budget_fits_inside_api_gateway_limit():
    s = Settings(invite_pepper="x")
    from app.bedrock_client import BedrockProvider  # noqa: F401  (import check only)

    # a call may start with min_call_seconds left; read_timeout(8)+connect(3) must fit inside it
    assert 8 + 3 <= s.min_call_seconds <= s.turn_budget_seconds < 29


def test_page_is_never_cached_but_hashed_assets_are(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html></html>")
    (tmp_path / "assets" / "app-abc123.js").write_text("1")
    monkeypatch.setenv("FRONTEND_DIR", str(tmp_path))
    c = TestClient(create_app(make_settings(), fresh_store(), FakeProvider()))
    page = c.get("/", headers={"If-None-Match": '"stale"'})
    assert page.status_code == 200 and page.headers["cache-control"] == "no-store" and "etag" not in page.headers
    assert "immutable" in c.get("/assets/app-abc123.js").headers["cache-control"]
    assert c.post("/v1/sessions").headers["cache-control"] == "no-store"


def test_text_and_fonts_are_sent_compressed_but_video_and_ranges_are_not(tmp_path, monkeypatch):
    """Owner, 2026-11-22: the site was slow on a desktop; script, styles and font went out uncompressed."""
    import gzip

    (tmp_path / "assets").mkdir()
    (tmp_path / "fonts").mkdir()
    (tmp_path / "index.html").write_text("<html></html>")
    (tmp_path / "assets" / "app-abc123.js").write_text("console.log('rien');\n" * 400)
    (tmp_path / "fonts" / "f.ttf").write_bytes(b"\0\1\0\0" + b"glyphs" * 800)
    (tmp_path / "intro.mp4").write_bytes(b"\0" * 5000)
    monkeypatch.setenv("FRONTEND_DIR", str(tmp_path))
    c = TestClient(create_app(make_settings(), fresh_store(), FakeProvider()))
    gz = {"Accept-Encoding": "gzip, br"}
    js = c.get("/assets/app-abc123.js", headers=gz)
    assert js.headers["content-encoding"] == "gzip" and "Accept-Encoding" in js.headers["vary"]
    assert int(js.headers["content-length"]) < len(js.content) // 5  # the wire size, far below the file
    font = c.get("/fonts/f.ttf", headers=gz)
    assert font.headers["content-type"] == "font/ttf" and font.headers["content-encoding"] == "gzip"
    assert c.get("/fonts/f.ttf", headers={**gz, "If-None-Match": font.headers["etag"]}).status_code == 304
    assert c.get("/fonts/f.ttf", headers={"Accept-Encoding": "identity"}).headers.get("content-encoding") is None
    video = c.get("/intro.mp4", headers=gz)
    assert "content-encoding" not in video.headers
    part = c.get("/intro.mp4", headers={**gz, "Range": "bytes=0-99"})
    assert part.status_code == 206 and len(part.content) == 100
    api = c.get("/v1/eula", headers=gz)
    assert api.headers["content-encoding"] == "gzip" and api.json()["version"]
    assert gzip.decompress(gzip.compress(b"x")) == b"x"


def test_sound_files_are_served_as_audio_with_the_security_headers(tmp_path, monkeypatch):
    from app.main import APP_CSP, SECURITY_HEADERS

    (tmp_path / "sound").mkdir()
    (tmp_path / "index.html").write_text("<html></html>")
    (tmp_path / "sound" / "fx-tick.ogg").write_bytes(b"OggS" + b"\0" * 2000)
    (tmp_path / "sound" / "fx-tick.mp3").write_bytes(b"ID3" + b"\0" * 2000)
    monkeypatch.setenv("FRONTEND_DIR", str(tmp_path))
    c = TestClient(create_app(make_settings(), fresh_store(), FakeProvider()))
    for name, ctype in (("ogg", "audio/ogg"), ("mp3", "audio/mpeg")):
        r = c.get(f"/sound/fx-tick.{name}", headers={"Accept-Encoding": "gzip"})
        assert r.status_code == 200 and r.headers["content-type"].startswith(ctype)
        assert "content-encoding" not in r.headers and r.headers["cache-control"] == "no-cache"
        assert r.headers["content-security-policy"] == APP_CSP
        for k, v in SECURITY_HEADERS.items():
            assert r.headers.get(k) == v
