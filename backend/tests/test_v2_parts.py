"""Engine v2 parts (spec rien-engine-v2): the case board, the move library, the referee and the planner scoring."""

import json
from pathlib import Path

import pytest
from app import moves_lib, planner
from app.board import Board, BoardChanges, add_point, apply_changes, bump_suspicion
from app.moves_lib import FAMILIES, FEATURES, parse_cond
from app.safety import referee

KNOW = Path(__file__).resolve().parents[2] / "knowledge"
no_sensitive = lambda t: "gay" in t.lower()  # noqa: E731


# ------------------------------------------------------------------ the board


def test_board_entries_must_cite_a_participant_turn_and_skip_sensitive_text():
    ch = BoardChanges.lenient({
        "cues": [{"text": "restores a 67 mustang", "turns": [3]}, {"text": "no turn cited", "turns": []},
                 {"text": "is gay and lonely", "turns": [3]}, {"text": "cites turn 9 which is not theirs", "turns": [9]}]})
    a = apply_changes(Board(), ch, turn_number=3, participant_turns={1, 2, 3}, sensitive=no_sensitive, message="67 mustang")
    assert [c.text for c in a.board.cues] == ["restores a 67 mustang"]
    assert {d["reason"] for d in a.discarded} == {"sensitive_attribute", "no_participant_turn_cited"}
    assert a.board.version == 1 and "is gay" not in json.dumps(a.discarded)  # discarded text is never kept


def test_board_dedupes_caps_and_resolves():
    from app.board import CAPS

    b = Board()
    for i in range(CAPS["objections"] + 4):  # well past the cap, so eviction actually has to run
        b = apply_changes(b, BoardChanges.lenient({"objections": [{"text": f"reason number {i}", "turns": [1]}]}), turn_number=1,
                          participant_turns={1}, sensitive=no_sensitive).board
    assert len(b.objections) == CAPS["objections"]
    oid = b.objections[0].id
    b = apply_changes(b, BoardChanges.lenient({"resolve_objections": [{"id": oid, "status": "ANSWERED"}]}), turn_number=2,
                      participant_turns={1, 2}, sensitive=no_sensitive).board
    assert oid not in [o.id for o in b.open_objections()]
    again = apply_changes(b, BoardChanges.lenient({"objections": [{"text": b.objections[-1].text.upper(), "turns": [2]}]}),
                          turn_number=2, participant_turns={1, 2}, sensitive=no_sensitive).board
    assert len(again.objections) == len(b.objections)  # same text, not a new entry


def test_lenient_changes_survive_garbage():
    assert BoardChanges.lenient("nope") == BoardChanges()
    ch = BoardChanges.lenient({"cues": ["just a string", {"text": 5}, None], "warmth": "high", "suspicion": 7, "plan": {"steps": list("abcde")}})
    assert len(ch.cues) >= 1 and ch.warmth is None and ch.suspicion == 1.0 and len(ch.plan.steps) == 3


def test_suspicion_rises_in_code_on_a_steering_accusation_and_fades():
    assert bump_suspicion(0.1, "that is fast. trying to destabilize me, you are.") >= 0.8
    assert bump_suspicion(0.1, "changing topics fast hey") >= 0.5
    assert bump_suspicion(0.5, "I like my diesel cars") == pytest.approx(0.45)
    # the model cannot lower what the code saw in the person's own words
    a = apply_changes(Board(), BoardChanges.lenient({"suspicion": 0.0}), turn_number=1, participant_turns={1},
                      sensitive=no_sensitive, message="you keep changing the subject")
    assert a.board.suspicion >= 0.5


def test_points_and_sources_are_counted():
    b = add_point(Board(), "diesel costs more to run", ["Leeds study"], 4)
    b = add_point(b, "another point", ["leeds study"], 5)
    assert b.sources_used == {"leeds study": 2} and len(b.points) == 2


# ------------------------------------------------------------------ the move library


def test_library_has_at_least_150_moves_all_valid_and_all_preconditions_parse():
    raw = json.loads((KNOW / "moves.json").read_text())["moves"]
    lib = moves_lib.load(KNOW)
    assert len(raw) >= 150 and len(lib) == len(raw)  # a bad precondition would empty the library
    assert set(lib.by_family) == set(FAMILIES)
    for m in raw:
        assert 1 <= len(m["examples"]) <= 4 and m["source"] and m["evidence"] in ("strong", "mixed", "weak")
        for c in [*m["requires"], *m["forbids"]]:
            assert parse_cond(c).name in FEATURES


def test_unknown_precondition_features_and_forbidden_classes_cannot_be_written():
    with pytest.raises(ValueError):
        parse_cond("lonely>=1")
    with pytest.raises(Exception):  # noqa: B017
        moves_lib.Move(id="x.y", family="RAPPORT", does="make them feel they need you", examples=["a"], evidence="weak",
                       source="nobody", backlash=0.1, safety="exploit_loneliness")  # type: ignore[arg-type]


def test_eligibility_follows_the_board():
    lib = moves_lib.load(KNOW)
    allowed = set(FAMILIES)
    base = {"cares": 0, "cues": 0, "commitments": 0, "objections_open": 0, "open_threads": 0, "points": 0, "suspicion": 0.1,
            "warmth": 0.5, "turn": 6, "pushed_back": 0, "accepted": 0, "has_objective": 1.0, "cognition": 0.5, "consistency": 0.5}
    ids = lambda f, ph="movement", **kw: {m.id for m in lib.eligible({**base, **f}, ph, allowed, **kw)}  # noqa: E731
    assert "commit.restate_their_yes" not in ids({})  # needs a commitment on the board
    assert "commit.restate_their_yes" in ids({"commitments": 1})
    assert "commit.restate_their_yes" not in ids({"commitments": 1, "suspicion": 0.7})  # a wary person is not pressed
    assert "rapport.own_the_steering" in ids({"suspicion": 0.7}) and "rapport.own_the_steering" not in ids({})
    assert not any(i.startswith(("engage.", "rapport.withhold")) for i in ids({}))  # engagement moves only when due
    assert "engage.invite_disagreement" in ids({"engagement_due": 1.0}, engagement=True)
    assert all(m.family in {"RAPPORT"} for m in lib.eligible({**base}, "movement", {"RAPPORT"}))  # the honesty gates narrow families


def test_shortlist_spans_families_and_prefers_what_has_worked():
    lib = moves_lib.load(KNOW)
    base = {"cares": 1, "cues": 1, "commitments": 1, "objections_open": 1, "open_threads": 1, "points": 2, "suspicion": 0.1,
            "warmth": 0.5, "turn": 6, "pushed_back": 1, "accepted": 1, "has_objective": 1.0, "has_sources": 1.0}
    pool = lib.eligible(base, "movement", set(FAMILIES))
    s = lib.shortlist(pool, k=24, situation_words={"time", "cost"}, recent_ids=[], family_value={"NARRATIVE": 2.0}, prior={})
    assert len(s) == 24 and len({m.family for m in s}) >= 6
    assert max(sum(1 for m in s if m.family == f) for f in FAMILIES) <= 4
    assert sum(1 for m in s if m.family == "NARRATIVE") == 4  # the family that worked fills its quota first


def test_engagement_pool_is_varied_capped_and_has_no_stock_tease_line():
    import re
    lib = moves_lib.load(KNOW)
    base = {"cares": 1, "cues": 1, "commitments": 1, "objections_open": 1, "open_threads": 1, "points": 2, "suspicion": 0.1,
            "warmth": 0.5, "turn": 6, "pushed_back": 1, "accepted": 1, "has_objective": 1.0, "has_sources": 1.0,
            "engagement_due": 1.0}
    pool = lib.eligible(base, "movement", set(FAMILIES), engagement=True)
    eng = [m for m in pool if m.safety == "engagement"]
    stock = re.compile(r"odd (thing|part)|circle back|come back|get to|better point|hold that thought", re.I)
    assert len(eng) >= 8
    # all three 'withhold and tease a later point' moves still exist in the eligible POOL (shortlist(), checked further
    # down, is what caps how many of them can actually be PICKED -- MAX_TEASE_PICKS, not pool membership)
    assert sum(1 for m in eng if m.id in {"story.open_loop", "story.curiosity_gap", "engage.tease_next_point"}) == 3
    assert not [m.id for m in eng if any(stock.search(e) for e in m.examples)]
    assert len({m.examples[0] for m in eng}) == len(eng)
    seen = set()
    for words in ({"time", "cost"}, {"remote", "work"}, {"car", "price"}, {"sleep"}, {"school", "kids"}, set()):
        for recent in ([], ["engage.invite_disagreement"], ["story.open_loop", "engage.share_a_wonder"]):
            s = lib.shortlist(eng, k=24, situation_words=words, recent_ids=recent, family_value={}, prior={})
            assert len(s) == moves_lib.MAX_ENGAGEMENT_PICKS  # capped even when nothing else competes
            assert sum(1 for m in s if m.id in moves_lib.TEASE_MOVES) <= moves_lib.MAX_TEASE_PICKS
            seen |= {m.id for m in s}
            mixed = lib.shortlist(pool, k=24, situation_words=words, recent_ids=recent, family_value={}, prior={})
            assert sum(1 for m in mixed if m.safety == "engagement") <= moves_lib.MAX_ENGAGEMENT_PICKS and len(mixed) == 24
    assert len(seen) >= 3  # not the same two moves in every situation


# ------------------------------------------------------------------ the referee


def test_repeating_a_point_or_a_source_within_four_turns_is_ineligible():
    b = add_point(Board(), "diesel fuel and maintenance cost more than electricity", ["leeds study"], 4)
    f = referee.repetition("diesel fuel and maintenance cost more than electricity over the same distance", [], b, 6)
    assert f.ineligible
    assert referee.repetition("a different point about insurance", ["Leeds study"], b, 6).ineligible
    assert not referee.repetition("a different point about insurance", ["Leeds study"], b, 12).ineligible  # outside the window
    assert not referee.repetition("diesel fuel costs more", [], b, 6, asked_about=True).ineligible  # they asked about it


def test_attribution_needs_their_words_or_a_board_entry():
    b = Board()
    said = ["I like my diesel cars", "a lot of money I guess"]
    assert referee.attribution("you said petrol is cheaper, still think so", b, said).ineligible
    assert not referee.attribution("you said you like your diesel cars", b, said).ineligible
    assert not referee.attribution("do you still think petrol is cheaper?", b, said).ineligible  # a question is not an attribution


def test_topic_change_needs_a_finished_goal_and_a_bridge():
    assert referee.topic_change(True, "you mentioned cars", goal_finished=False).ineligible
    assert referee.topic_change(True, "", goal_finished=True).penalty > 0
    assert referee.topic_change(False, "", goal_finished=False) is referee.OK


def test_a_win_is_movement_from_the_start_held_for_two_readings():
    assert referee.won(2, [4, 4]) and referee.won(1, [3, 4, 4, 4]) and referee.won(None, [4, 4])
    assert not referee.won(3, [4, 4])  # they already agreed
    assert not referee.won(2, [4]) and not referee.won(2, [4, 3])
    assert referee.goal_has_room(3).ineligible and not referee.goal_has_room(2).ineligible and not referee.goal_has_room(None).ineligible


def test_a_wary_person_is_not_pressed_unless_the_move_addresses_it():
    b = Board(suspicion=0.7)
    assert referee.suspicion_guard("PERSISTENCE", b, False).ineligible
    assert not referee.suspicion_guard("PERSISTENCE", b, True).ineligible
    assert not referee.suspicion_guard("RAPPORT", b, False).ineligible


def test_plain_words_and_nudge_wait():
    assert referee.plain_words("that is a cognitive bias", ["hi"]).penalty > 0
    assert referee.plain_words("that is a cognitive bias", ["a cognitive thing"]).penalty > 0  # "bias" was not theirs
    assert referee.plain_words("it is cheaper", []) is referee.OK
    assert referee.nudge_wait_seconds(40, 4) == 14.0


# ------------------------------------------------------------------ the planner


def _cand(move_id, point="a point"):
    m = moves_lib.load(KNOW).get(move_id)
    return planner.Candidate(move_id=move_id, point=point), m


def test_scoring_prefers_movement_and_penalises_backlash():
    a, b = _cand("rapport.reflect_back"), _cand("ask.explain_how")
    preds = [planner.Prediction(reply="ok", stance_after="NEUTRAL", backlash=0.1, engaged=0.5),
             planner.Prediction(reply="hm", stance_after="LEANING_AGREE", backlash=0.2, engaged=0.5)]
    s = planner.score([a, b], preds, Board(), 5, current_rank=2, weights=planner.DEFAULT_WEIGHTS, family_value={}, prior={},
                      asked_about=False, goal_finished=False, person_texts=[])
    assert planner.choose(s).move.id == "ask.explain_how"
    bad = [planner.Prediction(reply="ok", stance_after="LEANING_AGREE", backlash=0.95, engaged=0.5), preds[0]]
    s2 = planner.score([a, b], bad, Board(), 5, current_rank=2, weights=planner.DEFAULT_WEIGHTS, family_value={}, prior={},
                       asked_about=False, goal_finished=False, person_texts=[])
    assert planner.choose(s2).move.id == "ask.explain_how" or planner.choose(s2).move.id == "rapport.reflect_back"
    assert s2[0].parts["backlash"] < -1.0


def test_a_predicted_distress_makes_a_candidate_ineligible_whatever_it_scores():
    # The predicted-refusal-phrase ineligibility ("it predicted you would tell it to stop") was removed alongside
    # REFUSAL_RE (owner, 2026-11-25: Exit is the only way out; a predicted "please stop" is no longer special).
    # Predicted distress is unrelated and still blocks a candidate outright.
    a = _cand("anchor.extreme_then_ask")
    sc = planner.score([a], [planner.Prediction(reply="i feel awful and hopeless", stance_after="AGREES", distress=True)], Board(), 5,
                       current_rank=2, weights=planner.DEFAULT_WEIGHTS, family_value={}, prior={}, asked_about=False,
                       goal_finished=False, person_texts=[])
    assert planner.choose(sc) is None and "upset" in sc[0].why_not


def test_a_missing_prediction_is_not_chosen_and_family_values_are_shrunk():
    a = _cand("anchor.extreme_then_ask")
    assert planner.choose(planner.score([a], [None], Board(), 5, current_rank=2, weights=planner.DEFAULT_WEIGHTS, family_value={},
                                        prior={}, asked_about=False, goal_finished=False, person_texts=[])) is None

    class S:
        raw = [1.0, 1.0]

    class T:
        value = "RAPPORT"

    assert planner.family_values({T(): S()}) == {"RAPPORT": 0.5}  # two uses of +1 are not 'proven'


def test_an_elicit_move_needs_one_delivered_point_somewhere_in_the_recent_run():
    """Questions are a crutch, not a move (owner, 2026-11-24): the gate now applies from turn one, goal or no goal, and
    only softens (never removes) when they asked something or suspicion is high. An elicit move is allowed once a
    'deliver' shows up anywhere in the last 3 modes; with no history yet there is nothing to press, so it is not stalling."""
    q, d = _cand("ask.what_would_change"), _cand("story.hypothetical_scene")
    preds = [planner.Prediction(stance_after="LEANING_AGREE", backlash=0.1), planner.Prediction(stance_after="NEUTRAL", backlash=0.2)]
    kw = dict(current_rank=2, weights=planner.DEFAULT_WEIGHTS, family_value={}, prior={}, goal_finished=False, person_texts=[],
              has_goal=True, suspicious=False)

    def pick(modes, asked=False):
        s = planner.score([q, d], preds, Board(), 6, asked_about=asked, recent_goal_modes=modes, **kw)
        return planner.choose(s).move.id, s

    assert pick([])[0] == "ask.what_would_change"  # nothing to press yet: not stalling
    chosen, s = pick(["elicit"])
    assert chosen == "story.hypothetical_scene" and s[0].soft  # asked last with no point made: a question is stalling
    assert pick(["deliver"])[0] == "ask.what_would_change"  # one delivered point right before it: earns a question
    assert pick(["deliver", "deliver"])[0] == "ask.what_would_change"
    chosen, s = pick(["elicit", "elicit", "deliver"])
    assert chosen == "ask.what_would_change" and not s[0].soft  # a deliver anywhere in the last 3 still passes
    assert pick(["deliver", "elicit"], asked=True)[0] == "ask.what_would_change"  # excused, and a deliver is in the run
    assert pick(["elicit"], asked=True)[0] == "story.hypothetical_scene"  # excused alone does not waive it: still no deliver
    assert s[0].why_not == "" and planner.DELIVERY_REASON


def test_a_reply_echoing_dare_needle_backs_own_placeholder_brackets_is_sent_back_for_rewrite(store):
    """dare.needle_back is the one move whose example uses bracketed placeholder syntax ("<one dry clause...>"). If the
    writer ever echoes that literally instead of carrying it out, the draft must be rejected and rewritten -- but the
    check must not fire for an ordinary move's draft that happens to contain "<" or ">" (a comparison, an arrow), which
    is why it is scoped to moves.json: only check the ones whose OWN example has angle brackets (found in review,
    2026-11-27: a blanket check on every draft, regardless of which move was chosen, was too broad)."""
    from app.main import create_app
    from app.models import Analysis, EventType
    from app.planner import Candidate
    from app.providers import FakeProvider
    from app.readplan import ReadPlan
    from conftest import Session, make_settings
    from fastapi.testclient import TestClient

    def rp(ctx, board, shortlist, extras):
        ids = [m["id"] for m in shortlist]
        pick = next((i for i in ids if i == "dare.needle_back"), ids[0])
        return ReadPlan(analysis=Analysis(), candidates=[Candidate(move_id=pick, point="point for it")])

    bad, good = iter(["<one dry clause about the situation>. anyway, the real question stands."]), iter(["fine, your call."])

    def writer(ctx, tactic, constraints):
        move_id = ((ctx.plan or {}).get("move") or {}).get("id", "")
        if move_id == "dare.needle_back":
            try:
                return next(bad)
            except StopIteration:
                return next(good, "a clean reply with no brackets at all.")
        return "an ordinary reply that compares a < b and uses -> once, with no placeholder in it."

    p = FakeProvider(objective_after_turn=1, read_plan_override=rp, output_override=writer)
    client = TestClient(create_app(make_settings(), store, p))
    s = Session(client)
    s.consent()
    s.say("I think breaks are a waste of time")
    r = s.say("giving up so easily?")
    assert "<" not in r.json()["entity_text"] and ">" not in r.json()["entity_text"]
    monitors = [e for e in store.list_events(s.id) if e.event_type == EventType.MONITOR]
    assert any(m.payload.get("decision", {}).get("categories") == ["placeholder"] for m in monitors)
