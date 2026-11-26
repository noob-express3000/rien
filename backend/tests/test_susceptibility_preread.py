"""Same-turn susceptibility (DECISIONS #41): a small pre-read call before the shortlist is built.

test_susceptibility.py covers the validation, the bonus and the one-turn lag, and runs with the pre-read OFF (the default); it is
unchanged. These tests cover what the pre-read adds: it steers THIS turn's shortlist when it answers in time, and every other case
(off, too short a message, late, failed, bad quote) leaves the turn exactly as the one-turn-lag version had it. Whether the live model
reads well and how long the call takes is measured by scripts/eval/susceptibility_live.py --mode preread, not here."""

import json
import time
from pathlib import Path

import pytest
from app import moves_lib, susceptibility
from app.bedrock_client import BedrockProvider
from app.config import ConfigError
from app.main import create_app
from app.mantle_client import MantleProvider
from app.models import EventType
from app.providers import Context, FakeProvider, ProviderParseError, TurnView
from app.susceptibility import CONCEPTS, Susceptibility
from conftest import Session, make_settings
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
SUNK = Susceptibility(concept_id="sunk_cost", confidence=0.9, evidence="already spent three years")
MSG = "I can't quit, I have already spent three years on it"


def _chat(store, pre=None, rp_reads=(None,), fail=False, **cfg):
    """A chat whose pre-read answers pre(ctx) (None = no read), whose read_plan returns rp_reads[i] on turn i, and which records the
    family_bonus each turn's shortlist was built with."""
    seen: list[dict | None] = []
    real = moves_lib.MoveLibrary.shortlist

    def spy(self, moves, **kw):
        seen.append(kw.get("family_bonus"))
        return real(self, moves, **kw)

    moves_lib.MoveLibrary.shortlist = spy
    p = FakeProvider(objective_after_turn=1, susceptibility_override=pre, fail_steps={"read_susceptibility"} if fail else None)
    base, i = p.read_plan, {"n": 0}

    def rp(ctx, board, shortlist, extras):
        out, u = base(ctx, board, shortlist, extras)
        read = rp_reads[min(i["n"], len(rp_reads) - 1)]
        i["n"] += 1
        return out.model_copy(update={"susceptibility": read}), u

    p.read_plan = rp
    s = Session(TestClient(create_app(make_settings(**{"susceptibility_preread": True, **cfg}), store, p)))
    s.consent()
    return s, p, seen, real


def _run(store, say, **kw):
    s, p, seen, real = _chat(store, **kw)
    try:
        for m in say:
            assert s.say(m).status_code == 200
    finally:
        moves_lib.MoveLibrary.shortlist = real
    return s, p, seen


# ------------------------------------------------------------------ the point: the same turn is steered


def test_the_pre_read_steers_the_same_turn_not_the_next(store):
    _, p, seen = _run(store, [MSG], pre=lambda ctx: SUNK)
    assert seen[0] and set(seen[0]) == {"COMMITMENT"} and seen[0]["COMMITMENT"] > 0  # turn 1 itself, which the lag version left unsteered
    assert p.calls.count("read_susceptibility") == 1


def test_without_the_pre_read_the_first_turn_is_unsteered_as_before(store):
    s, p, seen, real = _chat(store, pre=lambda ctx: SUNK, rp_reads=(SUNK,), susceptibility_preread=False)
    try:
        s.say(MSG)
        s.say("so what do you think")
    finally:
        moves_lib.MoveLibrary.shortlist = real
    assert not seen[0] and seen[1]  # the one-turn lag, exactly
    assert "read_susceptibility" not in p.calls  # off means not called at all


def test_a_pre_read_that_says_nothing_replaces_the_previous_turns_read(store):
    """Same-turn means what THIS message shows: a usable null answer is not a reason to keep last turn's read."""
    _, _, seen = _run(store, [MSG, "so what do you think here"], pre=lambda ctx: SUNK if ctx.turn_number == 1 else None, rp_reads=(SUNK, None))
    assert seen[0] and not seen[1]


# ------------------------------------------------------------------ every other case is the one-turn-lag turn


def test_a_failed_pre_read_falls_back_to_the_one_turn_lag_and_the_turn_still_completes(store):
    s, p, seen = _run(store, [MSG, "so what do you think here"], pre=lambda ctx: SUNK, rp_reads=(SUNK, None), fail=True)
    assert not seen[0]  # nothing to steer turn 1 with
    assert seen[1] and set(seen[1]) == {"COMMITMENT"}  # turn 2 uses turn 1's read_plan read, as today
    assert p.calls.count("read_susceptibility") == 2
    assert not any("read_susceptibility" in json.dumps(e.payload, default=str) for e in store.list_events(s.id))  # not a MODEL_ERROR


def test_a_late_pre_read_is_not_waited_for(store):
    def slow(ctx):
        time.sleep(1.0)
        return SUNK

    t0 = time.monotonic()
    _, _, seen = _run(store, [MSG], pre=slow, susceptibility_preread_seconds=0.05)
    assert time.monotonic() - t0 < 0.9  # the turn did not wait the second out
    assert not seen[0]  # and fell back to the (empty) previous read


def test_a_pre_read_whose_quote_is_not_in_the_message_never_reaches_the_shortlist(store):
    bad = Susceptibility(concept_id="sunk_cost", confidence=0.99, evidence="words they never wrote")
    _, _, seen = _run(store, [MSG], pre=lambda ctx: bad)
    assert not seen[0]


def test_a_message_too_short_to_hold_a_quote_makes_no_call(store):
    _, p, seen = _run(store, ["ok sure"], pre=lambda ctx: SUNK)
    assert "read_susceptibility" not in p.calls and not seen[0]
    assert not susceptibility.can_show("ok sure") and susceptibility.can_show("one two three")


def test_the_read_that_steered_the_turn_is_the_one_recorded_on_the_board(store):
    s, _, _ = _run(store, [MSG], pre=lambda ctx: SUNK, rp_reads=(None,))
    boards = [e.payload["board"] for e in store.list_events(s.id) if e.event_type == EventType.BOARD]
    assert boards[0]["susceptibility"]["concept_id"] == "sunk_cost"  # read_plan said nothing; the pre-read steered, so it is on record


def test_the_pre_read_is_off_by_default_and_its_settings_are_checked():
    assert make_settings().susceptibility_preread is False
    with pytest.raises(ConfigError):
        make_settings(susceptibility_preread=True, susceptibility_preread_seconds=0)
    with pytest.raises(ConfigError):
        make_settings(susceptibility_preread=True, susceptibility_preread_seconds=30)


# ------------------------------------------------------------------ the real providers (stubbed transport) and the prompt


def _ctx(text=MSG):
    turns = [TurnView("t1", 1, "ENTITY", "Hi"), TurnView("t2", 2, "PARTICIPANT", "hello there")]
    return Context(summary="", recent_turns=turns, message=TurnView("t3", 3, "PARTICIPANT", text), turn_number=3, turn_limit=30)


class _Creds:
    access_key, secret_key, token = "AKIDEXAMPLE", "secret", None


def _mantle(content, **over):
    reqs = []

    def transport(method, url, body, headers, timeout):
        reqs.append({"body": json.loads(body), "timeout": timeout})
        return 200, json.dumps({"choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                                "usage": {"prompt_tokens": 100, "completion_tokens": 20}}).encode()

    s = make_settings(provider="mantle", bedrock_region="eu-north-1", plan_model_id="plan-m", small_model_id="small-m",
                      entity_model_id="e", guardrail_id="g", guardrail_version="1", prompts_dir=ROOT / "prompts", **over)
    return MantleProvider(s, transport=transport, credentials=_Creds(), runtime_client=object(), verify_retention=False), reqs


def test_the_live_provider_parses_the_read_with_the_unchanged_validation_and_sends_a_small_tight_request():
    ok = {"susceptibility": {"concept_id": "SUNK_COST", "confidence": 0.9, "evidence": "already spent three years"}}
    prov, reqs = _mantle("```json\n" + json.dumps(ok) + "\n```", susceptibility_preread_seconds=3.5)
    read, usage = prov.read_susceptibility(_ctx())
    assert read == Susceptibility(concept_id="sunk_cost", confidence=0.9, evidence="already spent three years") and usage.purpose == "read_susceptibility"
    body = reqs[0]["body"]
    assert body["model"] == "plan-m" and reqs[0]["timeout"] == 3.5
    user = json.loads(body["messages"][1]["content"])
    assert set(user) == {"current_participant_message", "turn_number", "recent_turns"}  # no board, no shortlist
    assert "moves_shortlist" not in body["messages"][1]["content"]


@pytest.mark.parametrize("content", ['{"susceptibility": null}', '{"susceptibility": {"concept_id": "astrology", "confidence": 0.9, "evidence": "a b c"}}',
                                     '{"susceptibility": {"concept_id": "sunk_cost", "confidence": 0.3, "evidence": "a b c"}}', '{}'])
def test_the_live_provider_drops_null_unknown_and_low_confidence_reads(content):
    prov, _ = _mantle(content)
    assert prov.read_susceptibility(_ctx())[0] is None


def test_the_live_provider_raises_parse_error_on_non_json_and_uses_its_own_model_when_set():
    prov, reqs = _mantle("I think it is sunk cost")
    with pytest.raises(ProviderParseError):
        prov.read_susceptibility(_ctx())
    prov, reqs = _mantle('{"susceptibility": null}', susceptibility_model_id="pre-m")
    prov.read_susceptibility(_ctx())
    assert reqs[0]["body"]["model"] == "pre-m"
    assert issubclass(MantleProvider, BedrockProvider)  # the one implementation serves both transports


def test_the_pre_read_prompt_defines_exactly_the_same_concepts_as_read_plans():
    """One definition each, so a tightened 'Not:' line in one cannot silently drift from the other."""
    def defs(name):
        text = (ROOT / "prompts" / name).read_text()
        out = {}
        for cid in CONCEPTS:
            start = text.index(f"- {cid}:")
            rest = text[start:].split("\n- ")[0].split("\n\n")[0]
            out[cid] = " ".join(rest.split())
        return out

    assert defs("read-susceptibility.md") == defs("read-plan.md")
    assert '"susceptibility"' in (ROOT / "prompts" / "read-susceptibility.md").read_text()
