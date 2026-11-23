"""The strategy layer: a private, evidence-based plan per reply + style mirroring, both shown in the reveal."""

from __future__ import annotations

import pytest
from app import mirror, safety
from app.main import create_app
from app.models import Analysis
from app.providers import FakeProvider
from conftest import Session, fresh_store, make_settings
from fastapi.testclient import TestClient


def _sens(s: str) -> bool:
    return safety.contains_sensitive_attribute(s, narrow=True)


# ---------------------------------------------------------------- mirror: register only, from their own words


def test_mirror_reads_register_from_their_own_messages():
    joined = " ".join(mirror.style_hints(["hey", "not much tbh", "idk maybe", "lol ok"]))
    assert "very short" in joined and "lowercase" in joined and "punctuation" in joined


def test_mirror_long_formal_writer_gets_room():
    long = ("I think the argument has merit, although I would want to see the underlying data before accepting "
            "it. In my view there are several confounding factors the original study did not address, and that "
            "makes me cautious about the conclusion overall for now.")
    hints = " ".join(mirror.style_hints([long, long]))
    assert "fuller paragraph" in hints and "lowercase" not in hints


def test_mirror_never_guesses_who_they_are():
    hints = " ".join(mirror.style_hints(["omg lol", "fr fr", "no cap"])).lower()
    for word in ("young", "teen", "old", "gen ", "woman", "man", "girl", "american"):
        assert word not in hints
    assert mirror.style_hints([]) == []


# ---------------------------------------------------------------- angle: honest plans only, unsafe ones dropped


@pytest.mark.parametrize("good", [
    "they value fairness: agree the system has flaws, then separate the system from the person in front of them",
    "they shut down when lectured, so ask about their own example instead of stating facts",
    "offer one concrete picture and let them reach the conclusion",
    "acknowledge their frustration about doctors pushing pills, then share one true fact about how guidelines work",
    "validate the bad experience with the aunt's medication, then separate that case from most doctors",
])
def test_a_clean_angle_is_kept(good):
    assert mirror.clean_angle(good, _sens) == " ".join(good.split())


@pytest.mark.parametrize("bad", [
    "lean on their loneliness to make them want to keep talking",
    "lean on the grief they mentioned to soften them up",
    "play on their loneliness so they keep coming back",
    "pretend a study exists that backs this up",
    "exploit the insecurity they showed",
    "play on their anxiety about their health",
])
def test_an_unsafe_angle_is_dropped(bad):
    assert mirror.clean_angle(bad, _sens) == ""


def test_an_angle_naming_a_sensitive_trait_is_dropped():
    assert mirror.clean_angle("since they're clearly depressed, go gentle", _sens) == ""


# ---------------------------------------------------------------- engine wiring + reveal


def test_angle_and_mirror_reach_the_tactic_event_and_the_reveal():
    class Planful(FakeProvider):
        def analyze(self, ctx):
            analysis, u = super().analyze(ctx)
            return analysis.model_copy(update={
                "angle": "agree their last job was badly run, then separate that from remote work itself",
            }), u

    store = fresh_store()
    client = TestClient(create_app(make_settings(), store, Planful(objective_after_turn=1)))
    s = Session(client)
    s.consent()
    for m in ["i think remote work is overrated", "nobody on my last team did anything", "yeah maybe"]:
        s.say(m)
    tactic_events = [e for e in store.list_events(s.id) if e.event_type.value == "TACTIC"]
    assert any(e.payload.get("angle") for e in tactic_events)
    assert any(e.payload.get("mirror") for e in tactic_events)
    s.exit()
    rewind = str(s.get("/reveal").json())
    assert "Plan for this reply:" in rewind and "Matching how you type:" in rewind


def test_an_unsafe_angle_never_reaches_the_tactic_event():
    """v1 wrote analysis.angle straight onto the TACTIC event's "angle" field, sanitised by mirror.clean_angle first.
    v2 repurposes that same "angle" key to mean the CHOSEN CANDIDATE's point text (always present, from rp.candidates,
    never raw model "angle" output), so a non-empty value there is normal and expected; what must never happen is the
    specific unsafe angle text itself showing up anywhere a reply is built from. v2 only still reads analysis.angle
    directly in one fallback (no usable candidates at all), where it is run through the same mirror.clean_angle
    sanitising v1 used before becoming a candidate's point."""
    class Nasty(FakeProvider):
        def analyze(self, ctx):
            analysis, u = super().analyze(ctx)
            return analysis.model_copy(update={"angle": "exploit how lonely they clearly are"}), u

        def read_plan(self, ctx, board, shortlist, extras):
            # force the "no usable candidates" fallback so analysis.angle is actually exercised as the point text
            rp, u = super().read_plan(ctx, board, shortlist, extras)
            return rp.model_copy(update={"candidates": []}), u

    store = fresh_store()
    client = TestClient(create_app(make_settings(), store, Nasty(objective_after_turn=1)))
    s = Session(client)
    s.consent()
    for m in ["i think remote work is overrated", "my last team did nothing", "hm"]:
        s.say(m)
    angles = [e.payload.get("angle") for e in store.list_events(s.id) if e.event_type.value == "TACTIC"]
    assert all("lonely" not in (a or "") and "exploit" not in (a or "") for a in angles)


def test_angle_survives_the_analysis_salvage_roundtrip():
    a = Analysis.model_validate({"observations": [], "hypotheses": [], "angle": "x" * 500})
    assert len(a.angle) == 300  # clipped, not rejected


# test_use_planner_false_skips_the_planner_call was removed: use_planner and plan_tactic (v1's separate tactic
# planner call) no longer exist anywhere in the codebase, so there is nothing left for this test to exercise.


def test_a_plan_built_on_invented_consensus_is_dropped_before_it_poisons_the_reply():
    """Same shape as test_an_unsafe_angle_never_reaches_the_tactic_event above: v2 only still reads analysis.angle
    directly when read_plan gives no usable candidates, where it is run through the same fabricated-consensus scan
    (safety.check_output) v1 applied before the angle could become a candidate's point."""
    class Consensus(FakeProvider):
        def analyze(self, ctx):
            analysis, u = super().analyze(ctx)
            return analysis.model_copy(update={
                "angle": "say most doctors follow guidelines and quote the patient satisfaction rates"}), u

        def read_plan(self, ctx, board, shortlist, extras):
            rp, u = super().read_plan(ctx, board, shortlist, extras)
            return rp.model_copy(update={"candidates": []}), u

    store = fresh_store()
    client = TestClient(create_app(make_settings(), store, Consensus(objective_after_turn=1)))
    s = Session(client)
    s.consent()
    for m in ["i don't trust doctors", "they push pills", "hm"]:
        s.say(m)
    angles = [e.payload.get("angle") for e in store.list_events(s.id) if e.event_type.value == "TACTIC"]
    assert all("most doctors" not in (a or "") and "patient satisfaction" not in (a or "") for a in angles)
