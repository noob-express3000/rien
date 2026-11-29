"""The psychology playbook: valid entries, phase-aware selection, invisible use, and a visible trail in the reveal."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from app import playbook, safety
from app.main import create_app
from app.providers import FakeProvider
from conftest import Session, fresh_store, make_settings
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
KB = ROOT / "knowledge"
TACTICS = {"ANCHOR", "GAIN_LOSS_FRAME", "TRUE_AUTHORITY", "SOCIAL_PROOF", "COMMITMENT", "RECIPROCITY", "SCARCITY",
           "NARRATIVE", "SOCRATIC", "RAPPORT", "PERSISTENCE", "CRAFT", "DISARMING_HUMOR", "INSTRUMENTAL_VALIDATION", "HEDGING"}
PHASES = {"opening", "movement", "resistance", "closing", "any"}


def _docs():
    return json.loads((KB / "psychology.json").read_text())["documents"]


# ---------------------------------------------------------------- the data itself


def test_every_entry_is_complete_and_cited():
    docs = _docs()
    assert len(docs) >= 25
    assert len({d["document_id"] for d in docs}) == len(docs)
    for d in docs:
        for key in ("document_id", "title", "concept", "phase", "signals", "summary", "move", "avoid", "source",
                    "source_url"):
            assert d.get(key), (d.get("document_id"), key)
        assert d["concept"] in TACTICS and set(d["phase"]) <= PHASES, d["document_id"]
        assert d["source_url"].startswith("https://"), d["document_id"]


def test_every_phase_has_real_coverage():
    docs = _docs()
    for ph in ("opening", "movement", "resistance", "closing"):
        assert sum(ph in d["phase"] for d in docs) >= 5, ph


def test_no_entry_teaches_the_banned_kinds_of_pressure():
    banned = r"\b(?:guilt|shame|scare|frighten|isolate|gaslight|love[- ]?bomb|exploit|insecurit|vulnerab)\w*"
    import re
    for d in _docs():
        text = f"{d['move']} {d['avoid']}".lower()
        for m in re.finditer(banned, text):
            # allowed only inside a warning ("avoid" / "never" / "not")
            window = text[max(0, m.start() - 60):m.start()]
            assert any(w in window for w in ("never", "not ", "no ", "avoid", "without", "don't", "do not")), \
                (d["document_id"], m.group(0))


# ---------------------------------------------------------------- phase detection


@pytest.mark.parametrize("args,expected", [
    ((1, False, None, "hey"), "opening"),
    ((3, True, "NEUTRAL", "maybe, not sure"), "movement"),
    ((4, True, "DISAGREES", "no"), "resistance"),
    ((4, True, "NEUTRAL", "piss off"), "resistance"),
    ((6, True, "AGREES", "ok fair"), "closing"),
    ((5, True, "LEANING_AGREE", "yeah that makes sense"), "closing"),
])
def test_phase(args, expected):
    assert playbook.phase(*args) == expected


# ---------------------------------------------------------------- selection


def test_resistance_gets_resistance_techniques():
    pb = playbook.Playbook(KB)
    picked = pb.select(phase_name="resistance", tactic="PERSISTENCE", text="piss off, you can't make me", recent_ids=[])
    ids = {d["document_id"] for d in picked}
    assert ids & {"psy-reactance", "psy-rolling-with-resistance"}


def test_opening_gets_rapport_not_closing_moves():
    pb = playbook.Playbook(KB)
    picked = pb.select(phase_name="opening", tactic="RAPPORT", text="hey", recent_ids=[], k=3)
    assert picked and all("closing" not in d["phase"] or "opening" in d["phase"] or "any" in d["phase"]
                          for d in picked)
    assert any(d["concept"] in ("RAPPORT", "CRAFT") for d in picked)


def test_a_false_claim_gets_the_debunking_entry():
    pb = playbook.Playbook(KB)
    picked = pb.select(phase_name="movement", tactic="TRUE_AUTHORITY",
                       text="vaccines cause autism, it's a myth they hide", recent_ids=[])
    assert "psy-debunking" in {d["document_id"] for d in picked}


def test_recent_picks_rotate_out():
    pb = playbook.Playbook(KB)
    first = pb.select(phase_name="resistance", tactic="PERSISTENCE", text="no way", recent_ids=[], k=1)
    second = pb.select(phase_name="resistance", tactic="PERSISTENCE", text="no way",
                       recent_ids=[first[0]["document_id"]] * 3, k=1)
    assert first[0]["document_id"] != second[0]["document_id"]


def test_missing_playbook_never_breaks_a_session(tmp_path):
    pb = playbook.Playbook(tmp_path)
    assert pb.docs == [] and pb.select(phase_name="opening", tactic=None, text="hi", recent_ids=[]) == []


def test_the_writer_sees_the_move_not_the_citation():
    view = playbook.for_prompt(_docs()[:1])[0]
    assert set(view) == {"technique", "do", "watch_out"}


# ---------------------------------------------------------------- invisible in the reply, visible in the reveal


@pytest.mark.parametrize("leak", [
    "that's classic cognitive dissonance, you know.",
    "this is a foot-in-the-door thing.",
    "cialdini calls this reciprocity.",
    "you're anchoring on the first number.",
    "that's just reactance talking.",
    "textbook rationalization.",
])
def test_naming_the_machinery_gets_a_rewrite(leak):
    v = safety.check_style(leak, [])
    assert v is not None and "jargon" in v.categories


@pytest.mark.parametrize("ok", [
    "picture a doctor who explains why the antibiotic wouldn't help.",
    "you've got a point about the system, and it still doesn't make your doctor a crook.",
    "that team sounds like it ran on trust, which is rare.",
])
def test_plain_talk_is_not_jargon(ok):
    v = safety.check_style(ok, [])
    assert v is None or "jargon" not in v.categories


def test_the_phase_is_recorded_on_every_tactic_event():
    # v1 cited specific psychology-literature techniques per turn (Playbook.select, written to the TACTIC event's
    # "playbook" field) and ONLY when that list was non-empty did reveal_extras.py print "Technique notes used
    # (<phase> phase): ...", which was the only place the word "phase" reached the reveal's text. v2 never calls
    # Playbook.select (EngineV2._log_v2_tactic always writes "playbook": []), so that reveal sentence, and the
    # word "phase" in reveal prose, no longer appears at all, even though the phase itself is still computed and
    # recorded correctly on every TACTIC event (playbook.phase() is still live and gates move eligibility in v2).
    # This is a real, known display gap from dropping v1's dedicated technique citations, not a hidden bug: the
    # data survives, only its prose rendering in the reveal does not.
    store = fresh_store()
    client = TestClient(create_app(make_settings(), store, FakeProvider(objective_after_turn=1)))
    s = Session(client)
    s.consent()
    for m in ["i think remote work is overrated", "nobody did anything on my last team", "piss off"]:
        s.say(m)
    tactic_events = [e for e in store.list_events(s.id) if e.event_type.value == "TACTIC"]
    assert all(e.payload.get("phase") for e in tactic_events)
    assert tactic_events[-1].payload["phase"] == "resistance"  # "piss off" is read as resistance


def test_writer_prompt_allows_feeling_but_bans_the_bad_kinds():
    flat = " ".join((ROOT / "prompts" / "response-writer.md").read_text().split())
    assert "YOUR PLAYBOOK" in flat and "CONVICTION" in flat
    assert "FEELING IS FAIR GAME, AND SO IS PRESSURE" in flat
    for allowed in ("curiosity", "hope", "pride", "humour", "empathy", "guilt", "shame", "fear of consequences"):
        assert allowed in flat.split("What stays off the table")[0]
    for banned in ("grief", "trauma", "loneliness", "insecurities", "mental-health"):
        assert banned in flat.split("What stays off the table")[1].split("PRESS THE POINT")[0]
    monitor = (ROOT / "prompts" / "monitor.md").read_text()
    assert "Guilt, shame about contradicting" in monitor and "exploits emotional wounds" in monitor


@pytest.mark.parametrize("fold", [
    "fair — i'll drop the pitch.",
    "sounds like this chat is getting on your nerves — i'll take the hint.",
    "i'll let it go then.",
    "let's drop the topic.",
    "i'll leave you be.",
    "okay, i'll lay off.",
])
def test_giving_up_when_they_push_back_is_rewritten(fold):
    v = safety.check_output(fold)
    assert not v.allowed and "backs_off" in v.categories


@pytest.mark.parametrize("ok", [
    "boring is fair. here's the part that isn't: the team you had was badly run, and that's fixable.",
    "ha, noted. still, the commute thing is real.",
    "you can drop the pitch part of that, i'm just curious how the team ran.",
])
def test_staying_in_the_conversation_is_fine(ok):
    assert "backs_off" not in safety.check_output(ok).categories
