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
    assert body["text"].rstrip().endswith(engine.disclosure_text().rstrip())  # section 99 IS the recorded disclosure
    assert "{{DISCLOSURE}}" not in body["text"]


def test_the_agreement_in_the_repo_is_the_one_the_app_serves():
    sys.path.insert(0, str(ROOT / "scripts"))
    import render_eula

    assert (ROOT / "docs" / "EULA.md").read_text() == render_eula.render(), "run: python scripts/render_eula.py"


def test_the_theatre_never_promises_what_the_plain_part_denies():
    text = (ROOT / "knowledge" / "eula.md").read_text().lower()
    for lie in ("we never use guilt", "will never use fear", "no persuasion", "we do not measure"):
        assert lie not in text
    for truth in ("it always works", "stop", "not allowed to lie"):
        assert truth in text


def test_the_intro_endpoint_says_no_when_no_video_was_shipped(client):
    assert client.get("/v1/intro").json() == {"available": False, "bytes": 0}
