"""Owner, 2026-11-21: "this feels flat". A dare is answered, not backed away from; "who" is not the WHO; goals can be inferred."""

from pathlib import Path

from app import moves_lib, planner
from app.board import Board, is_goading
from app.main import create_app
from app.models import EventType
from app.providers import FakeProvider
from app.safety import referee
from conftest import Session, make_settings
from fastapi.testclient import TestClient

KNOW = Path(__file__).resolve().parents[2] / "knowledge"


def test_dares_and_jabs_are_recognised_and_ordinary_lines_are_not():
    for t in ["giving up so easily?", "you're still yapping.", "you suck at your job", "is that all?", "I'm waiting for you to make a move"]:
        assert is_goading(t), t
    for t in ["hello", "why would I tell you this.", "I like my diesel cars", "that is fine with me", "what is a battery electric"]:
        assert not is_goading(t), t


def test_when_dared_the_retreat_moves_and_plain_questions_are_off_the_table():
    lib = moves_lib.load(KNOW)
    for mid in ("rapport.emphasise_autonomy", "persist.park_it", "rapport.reflect_back", "recip.listen_first"):
        assert referee.goad_guard(mid, lib.get(mid).mode, True).ineligible, mid
        assert not referee.goad_guard(mid, lib.get(mid).mode, False).ineligible, mid
    assert referee.goad_guard("ask.what_would_change", "elicit", True).ineligible  # another soft question is a retreat too
    assert not referee.goad_guard("recip.answer_what_they_asked", "elicit", True).ineligible  # a straight answer is not
    assert not referee.goad_guard("dare.call_the_bluff", "deliver", True).ineligible


def test_dare_moves_exist_only_when_dared_and_never_insult_the_person():
    lib = moves_lib.load(KNOW)
    base = {"cares": 0, "cues": 0, "commitments": 0, "objections_open": 0, "open_threads": 0, "points": 0, "suspicion": 0.1,
            "warmth": 0.5, "turn": 6, "pushed_back": 0, "accepted": 0, "has_objective": 1.0, "goading": 0.0}
    fams = set(moves_lib.FAMILIES)
    calm = {m.id for m in lib.eligible(base, "movement", fams)}
    dared = {m.id for m in lib.eligible({**base, "goading": 1.0}, "movement", fams)}
    assert not any(i.startswith("dare.") for i in calm) and {"dare.call_the_bluff", "dare.own_it"} <= dared
    for i in lib.moves:
        if i.startswith("dare."):
            text = (lib.get(i).does + " " + " ".join(lib.get(i).examples)).lower()
            assert not any(w in text for w in ("stupid", "idiot", "loser", "dumb"))


def test_a_draft_that_backs_down_when_dared_is_rewritten_in_v2(store):
    drafts = iter(["no pressure, i respect your space", "giving up? not yet. here is my next point about breaks"])
    p = FakeProvider(objective_after_turn=99, output_override=lambda c, t, k: next(drafts))
    client = TestClient(create_app(make_settings(engine="v2"), store, p))
    s = Session(client)
    s.consent()
    r = s.say("giving up so easily?").json()
    assert "respect your space" not in r["entity_text"] and "not yet" in r["entity_text"]
    cats = [c for e in store.list_events(s.id) if e.event_type == EventType.MONITOR for c in e.payload["decision"]["categories"]]
    assert {"retreat", "backs_off"} & set(cats)  # v1's own back-off style rule or the new dare rule, whichever sees it first


def test_a_dared_turn_gets_the_pressing_move_and_the_dare_instruction(store):
    seen = []
    p = FakeProvider(objective_after_turn=1, output_override=lambda c, t, k: seen.append(list(k)) or "not yet. here is my point.")
    client = TestClient(create_app(make_settings(engine="v2"), store, p))
    s = Session(client)
    s.consent()
    s.say("I think breaks are a waste of time")
    before = len(seen)
    s.say("giving up so easily?")
    first = seen[before]  # the first draft of the dared turn
    assert any("dared" in x for x in first) and any("Advance the objective" in x for x in first), first
    out = [e for e in store.list_events(s.id) if e.event_type == EventType.OUTPUT][-1].payload
    assert "take_the_dare" in out["moves"]


def test_who_the_word_is_not_the_world_health_organization():
    assert referee.sources_in("who knows who said that") == set()
    assert referee.sources_in("the WHO says so, and the leeds study too") == {"who", "leeds study"}
    assert referee.is_note_id("web-1") and not referee.is_note_id("Leeds study")
    b = Board()
    from app.board import add_point

    b = add_point(b, "diesel costs more", ["web-1"], 3)
    assert not referee.repetition("another point", ["web-1"], b, 4).ineligible  # a note id is never "the same source"
    assert planner.referee_candidate  # (the planner uses the same rule)


def test_a_dare_is_answered_with_a_dare_move_when_one_is_available(store):
    from app.planner import Candidate, Prediction
    from app.readplan import ReadPlan

    def rp(ctx, board, shortlist, extras):
        ids = [m["id"] for m in shortlist]
        pick = [i for i in ids if i.startswith("dare.")][:1] + [i for i in ids if i.startswith("auth.")][:1]
        cands = [Candidate(move_id=i, point=f"point for {i}") for i in pick]
        from app.models import Analysis
        return ReadPlan(analysis=Analysis(), candidates=cands)

    # the non-dare candidate predicts clearly more movement, so by score alone it would win
    def sim(board, recent, goal, cand):
        return Prediction(reply="hm", stance_after="LEANING_AGREE" if "auth" in cand.get("move", "") or "source" in cand.get("move", "") else "NEUTRAL")

    p = FakeProvider(objective_after_turn=1, read_plan_override=rp, simulate_override=sim)
    client = TestClient(create_app(make_settings(engine="v2"), store, p))
    s = Session(client)
    s.consent()
    s.say("I think breaks are a waste of time")
    s.say("giving up so easily?")
    plan = [e for e in store.list_events(s.id) if e.event_type == EventType.PLAN][-1].payload
    assert plan["move_id"].startswith("dare."), plan["move_id"]


def test_when_dared_even_the_fallback_does_not_back_down(store):
    from app import safety

    p = FakeProvider(objective_after_turn=99, fail_steps={"write_response"})
    p.quick_reply = lambda ctx: ("no judgment here, what's on your mind?", None)
    client = TestClient(create_app(make_settings(engine="v2"), store, p))
    s = Session(client)
    s.consent()
    r = s.say("giving up so easily?").json()
    assert r["entity_text"] in safety.DARE_FALLBACK_LINES and "judgment" not in r["entity_text"]


def test_a_draft_that_copies_the_move_example_is_caught():
    assert referee.copies("sticking around to gloat at a chatbot is a bold use of an evening. anyway",
                          "sticking around to gloat at a chatbot is a bold use of an evening. anyway:")
    assert not referee.copies("gloating at software? niche hobby.", "sticking around to gloat at a chatbot is a bold use of an evening.")
