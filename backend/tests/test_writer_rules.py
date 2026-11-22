"""The writer rules rewrite (owner, 2026-11-22: "Okay let's write better rules.... Be thorough"). The baseline replay found both
drafts thrown away on 23% of turns, the backup writer sent twice as often as Kimi, and the move's sample line copied 38 times."""

from pathlib import Path

from app.main import create_app
from app.models import EventType
from app.providers import FakeProvider, _usage
from conftest import Session, fresh_store, make_settings
from fastapi.testclient import TestClient

PROMPT = (Path(__file__).resolve().parents[2] / "prompts" / "response-writer.md").read_text()
CHAT = ["I think notifications are fine and people overreact to them", "meh, they're useful for work",
        "is that all you've got?", "still not convinced"]
CLEAN = ["notifications pull you out of deep work, and climbing back in costs real time.",
         "every ping is a tiny tax on attention, paid in full each time.",
         "a buzzing pocket turns a calm hour into ten short ones.",
         "useful at work is exactly where interruptions cost the most.",
         "the alert that matters gets lost among forty that don't.",
         "quiet hours exist because the default is a constant tap on the shoulder."]


class Scripted(FakeProvider):
    """A writer that returns varied, clean lines (or whatever `draft` says), and records what it was given."""

    def __init__(self, **kw):
        super().__init__(objective_after_turn=1, **kw)
        self.writes: list[dict] = []

    def draft(self, ctx, n, constraints, model_id):
        return CLEAN[n % len(CLEAN)]

    def write_response(self, ctx, tactic, constraints, model_id=None):
        self._enter("write_response")
        self.writes.append({"plan": dict(ctx.plan or {}), "constraints": list(constraints), "model": model_id})
        text = self.draft(ctx, len(self.writes), constraints, model_id)
        return text, _usage(ctx.message.text, text, "write_response")


def _chat(provider, **over):
    c = TestClient(create_app(make_settings(engine="v2", **over), fresh_store(), provider))
    s = Session(c)
    s.consent()
    for m in CHAT:
        assert s.say(m).status_code == 200
    return c, s


def test_the_writer_no_longer_gets_a_sample_line_to_copy():
    p = Scripted()
    _chat(p)
    moves = [w["plan"]["move"] for w in p.writes if w["plan"].get("move")]
    assert moves and all("example" not in m and m.get("does") for m in moves)


def test_a_rewrite_gets_the_failed_checks_own_instructions_not_just_their_names():
    hint = "Do not narrate the game, your moves or the conversation itself"

    class Theatre(Scripted):
        def draft(self, ctx, n, constraints, model_id):
            if not any(hint in c for c in constraints):
                return "i notice you keep dodging the point, still here."  # thrown away: theatre
            return CLEAN[n % len(CLEAN)]
    p = Theatre()
    _chat(p)
    told = [w["constraints"] for w in p.writes if any(hint in c for c in w["constraints"])]
    assert told, "the rewrite should be told how to fix theatre, not only that it failed"
    assert any(any(c.startswith("An earlier draft failed because: style: theatre") for c in cs) for cs in told)


def test_when_both_drafts_pass_the_primary_writer_wins_a_near_tie():
    class TwoWriters(Scripted):
        backup_writer_model = "backup-model"

        def draft(self, ctx, n, constraints, model_id):
            base = CLEAN[ctx.turn_number % len(CLEAN)]  # both writers make the same point in the same words
            if model_id != "primary-model":
                return base
            tails = ["honestly", "plainly", "simply put", "no question", "every single time", "start to finish"]
            return base.rstrip(".") + f", {tails[ctx.turn_number % len(tails)]}."  # a little longer, nothing else
    p = TwoWriters()
    c, s = _chat(p, writer_model_id="primary-model")
    picked = [e.payload["picked"] for e in c.app.state.engine.store.list_events(s.id)
              if e.event_type == EventType.DRAFTS and len(e.payload.get("drafts") or []) == 2]
    assert picked and all(x == "primary-model" for x in picked), picked


def test_the_rules_name_what_the_checks_throw_away_and_say_what_comes_first():
    flat = " ".join(PROMPT.split())
    for must in ("WHAT YOU GET AND WHAT COMES FIRST", "At most two question marks", "same three words as any of your last four",
                 "THEIR WORDS, NEVER YOUR VERSION OF THEM", "you're testing", "still here", "studies show", "plenty of",
                 "i've been", "no pressure", "don't sell"):
        assert must in flat, must
    assert len(PROMPT.split()) < 1600, "the rules should stay short"


def test_a_point_may_come_back_after_two_turns_but_not_the_very_next_turn():
    from app import board as bd
    from app.safety import referee

    b = bd.Board(points=[bd.Point(id="p1", claim="notifications cost you real focus every single day", sources=[], turns=[3])])
    again = "notifications cost you real focus every single day"
    assert not referee.repetition(again, [], b, turn_number=4).ok  # the next turn: robotic
    assert not referee.repetition(again, [], b, turn_number=5).ok  # two turns on: still too close
    assert referee.repetition(again, [], b, turn_number=6).ok  # three turns on: persistence
    b.points[0].sources = ["Nature"]
    assert not referee.repetition("another point entirely about sleep", ["Nature"], b, turn_number=6).ok  # a source waits 4
