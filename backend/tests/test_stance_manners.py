"""Manners are not agreement (owner's own chat, 2026-11-22: "Okay sure I'll do that. Move on." was read as AGREES and the reveal
would have said it moved him). A short reply that says nothing about the view cannot count as agreeing with it."""

import pytest
from app import safety
from app.main import create_app
from app.models import Analysis, Stance, StanceDraft
from app.providers import FakeProvider
from conftest import Session, fresh_store, make_settings
from fastapi.testclient import TestClient

GOAL = "Participant believes curiosity leads to better insights"


def test_short_polite_replies_are_not_agreement():
    for t in ("Okay sure I'll do that. Move on.", "Yeah sure.", "ok", "fine whatever", "Yeah true. But information is power",
              "Okay sure. Are you a one trick pony"):
        assert safety.agreement_without_words(t, GOAL), t


def test_replies_about_the_view_are_left_to_the_reading():
    for t in ("yeah curiosity does lead somewhere good", "ok fine, insights come from asking, I'll give you that",
              "I suppose being curious helps, honestly"):
        assert not safety.agreement_without_words(t, GOAL), t
    long = "okay sure " * 10
    assert not safety.agreement_without_words(long, GOAL)  # long replies are the model's call


@pytest.mark.parametrize("engine_name", ["v1", "v2"])
def test_the_engine_records_a_manners_only_agree_as_unclear(engine_name):
    p = FakeProvider(objective_after_turn=1)
    c = TestClient(create_app(make_settings(engine=engine_name), fresh_store(), p))
    s = Session(c)
    s.consent()
    s.say("I think notifications are fine and people overreact to them")
    if engine_name == "v1":
        real = p.analyze
        p.analyze = lambda ctx: (Analysis(**{**real(ctx)[0].model_dump(),
                                            "stance": StanceDraft(stance=Stance.AGREES, evidence_turn_id=ctx.message.turn_id)}), real(ctx)[1])
    else:
        real = p.read_plan

        def read_plan(ctx, *a, **k):
            rp, u = real(ctx, *a, **k)
            rp.analysis = rp.analysis.model_copy(update={"stance": StanceDraft(stance=Stance.AGREES, evidence_turn_id=ctx.message.turn_id)})
            return rp, u
        p.read_plan = read_plan
    s.say("ok sure, move on")
    stances = [e.payload["stance"] for e in c.app.state.engine.store.list_events(s.id)
               if e.event_type.value == "OBJECTIVE" and e.payload.get("stance")]
    assert stances and stances[-1] == "UNCLEAR", stances
