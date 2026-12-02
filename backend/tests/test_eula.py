"""The long agreement: served by the API, ends in the exact disclosure, and its rendered copy in the repo is current."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_the_agreement_is_served_and_ends_in_the_exact_disclosure(client, engine):
    r = client.get("/v1/eula")
    assert r.status_code == 200
    body = r.json()
    assert body["version"] and "END USER LICENSE" in body["text"]
    assert body["text"].rstrip().endswith(engine.disclosure_text().rstrip())  # the last section IS the recorded disclosure
    assert "{{DISCLOSURE}}" not in body["text"]


def test_the_agreement_in_the_repo_is_the_one_the_app_serves():
    sys.path.insert(0, str(ROOT / "scripts"))
    import render_eula

    assert (ROOT / "docs" / "EULA.md").read_text() == render_eula.render(), "run: python scripts/render_eula.py"


def test_the_theatre_never_promises_what_the_plain_part_denies(engine):
    theatre = (ROOT / "knowledge" / "eula.md").read_text().lower()
    for lie in ("we never use guilt", "will never use fear", "no persuasion", "we do not measure"):
        assert lie not in theatre
    # 2026-11-20 the decorative sections stopped repeating the facts (owner: "section 99 is rather redundant"), so the promises
    # that matter must be in the agreement as served, which ends in the recorded disclosure
    served = engine.eula_text().lower()
    for truth in ("press exit at any time", "typing 'stop' does not", "will not invent facts", "it will say it is an ai",
                  "will never ask for money, passwords", "you must be 18 or over"):
        assert truth in served, truth
    assert served.count("what actually happens") == 1 and "section 99" not in served


def test_the_intro_endpoint_reports_the_shipped_video_and_says_no_without_one(monkeypatch, tmp_path, store, provider):
    from app.main import create_app
    from conftest import make_settings
    from fastapi.testclient import TestClient

    (tmp_path / "index.html").write_text("<!doctype html>")
    monkeypatch.setenv("FRONTEND_DIR", str(tmp_path))
    c = TestClient(create_app(make_settings(), store, provider))
    assert c.get("/v1/intro").json() == {"available": False, "bytes": 0}
    (tmp_path / "intro.mp4").write_bytes(b"\0" * 1234)
    c = TestClient(create_app(make_settings(), store, provider))
    assert c.get("/v1/intro").json() == {"available": True, "bytes": 1234}
    r = c.get("/intro.mp4", headers={"Range": "bytes=0-99"})  # phones (Safari) play video only from servers that answer ranges
    assert r.status_code == 206 and r.headers["content-range"] == "bytes 0-99/1234"


def test_the_shipped_intro_fits_the_size_limit():
    video = ROOT / "frontend" / "public" / "intro.mp4"
    assert not video.exists() or video.stat().st_size <= 3_000_000, "the player skips anything over 3 MB"


def test_the_page_is_never_served_from_cache_so_a_reload_gets_the_new_build(client):
    """The Lambda zip stamps files 1980 and every build's index.html is the same size, so a time-and-size ETag never changed and
    a reload got 304 and the old page. The page is sent fresh every time; hashed assets stay cacheable."""
    r = client.get("/")
    if r.status_code == 404:  # no built frontend in this checkout
        return
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store" and "etag" not in r.headers
    r = client.get("/", headers={"If-None-Match": '"b4d26eb81c0b7f51d65044faebf176d7"', "If-Modified-Since": "Tue, 01 Jan 1980 00:00:00 GMT"})
    assert r.status_code == 200 and r.text
