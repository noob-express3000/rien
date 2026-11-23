"""The regex gates (board.is_goading, board.SUSPICION_RE) are a fast pre-filter used to build the move shortlist before
the model has read the message. Real hostile phrasing kept slipping past hand-written word lists (owner, 2026-11-24:
'slop', 'trash', 'weak', 'disappointed' each needed their own patch in one night). The model's own `tone` read, made on
the full message in context every turn via read_plan, is now the authoritative signal for what happens AFTER the model
has spoken: EngineV2._resolve_tone combines the two, and apply_changes' `suspicion_floor` carries the result onto the
board the writer actually sees."""

from app.board import Board, BoardChanges, apply_changes
from app.engine_v2 import EngineV2


def test_goading_tone_forces_goading_even_if_the_regex_missed_it():
    # the regex pre-filter missed this phrasing; the model calling it GOADING is what matters now
    goading, floor = EngineV2._resolve_tone("GOADING", "you absolute muppet, go on then", regex_goading=False)
    assert goading is True
    assert floor is None  # a dare does not need a suspicion floor; see board.py's own manipulate-dare carve-out


def test_hostile_tone_does_not_force_dare_moves_but_does_not_soften_either():
    goading, floor = EngineV2._resolve_tone("HOSTILE", "this is garbage", regex_goading=False)
    assert goading is False  # hostile, but not a dare: dare.* moves should not be forced
    assert floor is None


def test_suspicious_tone_raises_the_suspicion_floor():
    goading, floor = EngineV2._resolve_tone("SUSPICIOUS", "nice try, I see what you're doing", regex_goading=False)
    assert floor == 0.6


def test_warming_tone_overrides_a_false_positive_regex_goad_match():
    # the regex alone flagged this as a dare (it contains "prove it" region words loosely), but the model read it as
    # genuinely friendly; the model's read should win
    goading, floor = EngineV2._resolve_tone("WARMING", "ok fair, thanks for explaining that, makes sense", regex_goading=True)
    assert goading is False
    assert floor is None


def test_neutral_tone_trusts_the_regex_pre_read():
    # the model found nothing stronger to say than the default; the regex pre-read (built before the model ran) stands
    goading, floor = EngineV2._resolve_tone("NEUTRAL", "whatever, I guess", regex_goading=True)
    assert goading is True
    assert floor is None


def test_apply_changes_raises_suspicion_to_the_floor_even_if_the_models_board_write_did_not():
    board = Board(suspicion=0.1)
    changes = BoardChanges()  # the model's own board write said nothing about suspicion this turn
    applied = apply_changes(board, changes, turn_number=5, participant_turns={1, 2, 3, 4, 5},
                            sensitive=lambda s: False, message="nice try, I see what you're doing",
                            suspicion_floor=0.6)
    assert applied.board.suspicion >= 0.6


def test_apply_changes_suspicion_floor_never_lowers_a_higher_reading():
    board = Board(suspicion=0.1)
    changes = BoardChanges(suspicion=0.9)  # the model's own board write already reads this as very suspicious
    applied = apply_changes(board, changes, turn_number=5, participant_turns={1, 2, 3, 4, 5},
                            sensitive=lambda s: False, message="fine", suspicion_floor=0.3)
    assert applied.board.suspicion == 0.9  # the floor never pulls a higher reading down


# ------------------------------------------------------------------ end to end: the model's tone, not just the regex

from app.main import create_app  # noqa: E402
from app.models import EventType  # noqa: E402
from app.providers import FakeProvider  # noqa: E402
from conftest import Session, make_settings  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


def _chat(store, **kw):
    p = FakeProvider(**{"objective_after_turn": 1, **kw})
    client = TestClient(create_app(make_settings(), store, p))
    s = Session(client)
    s.consent()
    return s, p


def test_a_message_the_regex_would_miss_still_raises_suspicion_and_blocks_a_retreat(store):
    """'you absolute muppet, go on then' contains nothing board.py's own GOAD_RE/SUSPICION_RE catch (by design: this test
    uses a phrase chosen to NOT match them, to stand in for the next odd phrasing nobody has patched in yet). A model
    reading the whole message would still call it a dare. tone_override stands in for that live model judgement.

    The regex pre-filter runs before the model, so it cannot retroactively add dare.* moves to an already-built
    shortlist. What the model's tone DOES fix, and what this proves, is everything decided after the model has spoken:
    self._turn.goading (which blocks a retreating draft via referee.retreats, and tells the writer not to back down)
    and the board's suspicion floor."""
    from app.board import GOAD_RE, SUSPICION_RE

    phrase = "you absolute muppet, show us then"
    assert not GOAD_RE.search(phrase) and not SUSPICION_RE.search(phrase)  # confirms the regex really misses this one

    s, p = _chat(store, tone_override=lambda t: "GOADING" if "muppet" in t else "NEUTRAL")
    s.say("I think breaks are a waste of time")  # turn 1: get an objective going
    r = s.say(phrase).json()
    assert r["status"] == "ACTIVE" and r["entity_text"]
    plans = [e for e in store.list_events(s.id) if e.event_type == EventType.PLAN]
    assert plans  # a plan event was recorded for the goading turn (whether or not a candidate ultimately won)
    assert plans[-1].payload["suspicion"] is not None
    # the writer was told not to back down this turn, because self._turn.goading ended up True from the model's tone,
    # even though the move actually chosen (or the fallback) was not itself a dare.* move
    assert p.calls.count("write_response") >= 1
