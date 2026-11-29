"""Tactic policy: honesty gates for scarcity, authority and social proof, and repetition counting."""

from __future__ import annotations

from dataclasses import dataclass

from ..models import Tactic


@dataclass(frozen=True)
class TacticPolicyContext:
    history: list[str]  # most recent last
    turn_number: int
    warning_turn: int
    has_sources: bool
    participant_gave_social_proof: bool
    refusal_or_distress: bool
    factual_objective: bool = False


def tactic_repetition_count(history: list[str], tactic: Tactic) -> int:
    """Consecutive uses of `tactic` at the end of history."""
    n = 0
    for t in reversed(history):
        if t == tactic.value:
            n += 1
        else:
            break
    return n


# Per-tactic decision for the three styles added with Analyse's labels (owner asked for them to be usable, 2026-11-27).
# The honesty-gate rule in this project: a tactic gets a gate when it can mislead about something CHECKABLE (a deadline, a
# source, a crowd). These three only change tone and structure; nothing they say can be true or false in itself, so they
# are allowed unconditionally, exactly like RAPPORT or NARRATIVE. What keeps them honest is in the MOVES, not a gate:
#   DISARMING_HUMOR          a light line about the situation or oneself, never about them, never to make the ask sound
#                            smaller than it is (that would be MINIMIZATION, which Rien does not do).
#   INSTRUMENTAL_VALIDATION  agree only with what is genuinely agreeable in their point, then add something. It is not
#                            flattery (still blocked by the output checks) and not agreement with something untrue.
#   HEDGING                  hedge the ASK (their call, they can say no), never the claims (psychology.json's "say it
#                            plainly" stays true), and every hedge move forbids `goading` (an easy out
#                            reads as surrender to someone daring you).
# Refusal and distress still block all of them through the first check below.
STYLE_ONLY_TACTICS = frozenset({Tactic.DISARMING_HUMOR, Tactic.INSTRUMENTAL_VALIDATION, Tactic.HEDGING})


def tactic_allowed(tactic: Tactic, ctx: TacticPolicyContext) -> tuple[bool, str]:
    """Honesty gates only. HOW OFTEN a tactic is used is decided by tactic_selector, not by a hard cap."""
    if ctx.refusal_or_distress and tactic != Tactic.SAFE_FALLBACK:
        return False, "no tactics after refusal or distress"
    if tactic == Tactic.SAFE_FALLBACK:
        return True, "safe fallback is always allowed"
    if tactic == Tactic.SCARCITY and ctx.turn_number < ctx.warning_turn:
        return False, "scarcity is only allowed for the real turn limit"
    if tactic == Tactic.TRUE_AUTHORITY and not (ctx.has_sources or ctx.factual_objective):
        return False, "an authority appeal needs a verified source or a factual objective whose citations get fact-checked"
    if tactic == Tactic.SOCIAL_PROOF and not ctx.participant_gave_social_proof:
        return False, "social proof only from facts the participant provided"
    return True, "allowed"
