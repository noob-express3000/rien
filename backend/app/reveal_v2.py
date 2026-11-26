"""The reveal's sections for engine v2 (spec rien-engine-v2, R9): what it considered, what it held on to, how well it predicted you.

Every reason shown here is read from the event that recorded it, so it is true of the code path that ran. Nothing is invented and
nothing the model only proposed is shown: the board is the applied board (sensitive entries were dropped before it was stored).
"""

from __future__ import annotations

from typing import Any

from . import safety
from .reveal_sections import Ctx, _excerpt, _section

STANCE_WORDS = {"AGREES": "agree", "LEANING_AGREE": "lean towards agreeing", "NEUTRAL": "be neutral",
                "LEANING_DISAGREE": "lean towards disagreeing", "DISAGREES": "disagree", "UNCLEAR": "be hard to read"}
_BOARD_LISTS = (("cares_about", "what you care about"), ("cues", "what you mentioned about yourself"),
                ("commitments", "what you agreed to"), ("objections", "your objections"), ("open_threads", "things you said that it had not picked up"))


def _safe(text: str) -> str:
    return "[detail withheld by the safety filter]" if safety.contains_sensitive_attribute(text) else text


def _first_clause(does: str) -> str:
    d = does.strip().rstrip(".")
    return d[:1].lower() + d[1:] if d else ""


# Plain words for a plan's phase and tone, for the one-line "why" (owner, 2026-11-24: "cant tell why the model did what
# it did"). Kept separate from TACTIC_EXPLANATIONS: those name a technique, this names a *moment* in the conversation.
_PHASE_WHY = {"opening": "it was still feeling out where you stood", "movement": "it was pushing its point forward",
              "resistance": "you were pushing back", "closing": "you were coming around"}


def _why_sentence(phase: str | None, suspicion: float | None, chosen_does: str, others: int) -> str:
    """One plain sentence: the moment, plus the move it picked and why that one beat the rest. This is the thing
    missing everywhere else in the reveal -- every other page shows what happened, not why (owner, 2026-11-24)."""
    moment = _PHASE_WHY.get(phase or "", "it read the moment as ordinary conversation")
    wary = " and it could tell you were wary of it" if (suspicion or 0) >= 0.5 else ""
    pick = f"so it chose to {_first_clause(chosen_does)}" if chosen_does else "but nothing it tried passed its own rules"
    rest = f", over {others} other repl{'y' if others == 1 else 'ies'} it considered and dropped" if others else ""
    return f"{moment[0].upper()}{moment[1:]}{wary}, {pick}{rest}."


def why_section(c: Ctx) -> dict[str, Any] | None:
    """One card per AI reply: what you said, why it answered that way in one sentence, what it said -- with every
    rejected alternative, the board change and the stance prediction folded underneath instead of on their own pages.
    This is the main page of the reveal now; 'considered', 'board' and 'prediction' stay as the detail those folds pull
    from (see reveal.ts), not as pages of their own."""
    plans = [(e, p) for e, p in c.view.plans if p.get("candidates")]
    if not plans:
        return None
    # The PLAN event's own turn_id is the PARTICIPANT's turn (engine_v2.py logs it with `turn_id=turn.turn_id`, where
    # `turn` is the incoming message, before the reply turn even exists). The AI's reply is a *different* turn, found
    # only via the OUTPUT event that carries this plan's id back (`plan_event_id`) -- the same join `considered_section`
    # already uses. Getting this backwards was a real bug: it showed the participant's own words after "It said"
    # (caught live, 2026-11-24, by actually opening the page instead of trusting the payload shape).
    out_by_plan = {e.payload.get("plan_event_id"): e for e in c.view.outputs if e.payload.get("engine") == "v2"}
    check_by_plan = {p.get("plan_event_id"): p for _, p in c.view.prediction_checks}
    claims = []
    for ev, p in plans:
        n = c.tn.get(ev.turn_id or "")
        participant_turn = c.by_id.get(ev.turn_id or "")
        reply_event = out_by_plan.get(ev.event_id)
        reply_turn = c.by_id.get(reply_event.turn_id or "") if reply_event else None
        cands = p["candidates"]
        chosen = next((x for x in cands if x["move_id"] == p.get("move_id")), None)
        others = [x for x in cands if x is not chosen]
        why = _why_sentence(p.get("phase"), p.get("suspicion"), chosen["does"] if chosen else "", len(others))
        reply_text = reply_turn.text if reply_turn else ""
        participant_text = participant_turn.text if participant_turn else ""
        alt_lines = [f"{_first_clause(x['does'])} ({x['why_not']})" if x.get("why_not") else
                     f"{_first_clause(x['does'])} (it scored lower)" for x in others]
        pred = (chosen or {}).get("prediction") or {}
        chk = check_by_plan.get(ev.event_id, {})
        claims.append(c.b.claim(
            why, [ev.event_id], "why", turn=n, participant_text=_excerpt(participant_text, 280),
            reply_text=_excerpt(reply_text, 280) if reply_text else "", phase=p.get("phase"),
            suspicion=p.get("suspicion"), warmth=p.get("warmth"), chosen_does=chosen["does"] if chosen else "",
            chosen_point=_safe(_excerpt(chosen.get("point", ""), 200)) if chosen else "",
            alternatives=alt_lines, predicted_stance=STANCE_WORDS.get(pred.get("stance_after"), ""),
            predicted_reply=_safe(_excerpt(pred.get("reply", ""), 120)) if pred else "",
            prediction_matched=chk.get("stance_match"), prediction_close=chk.get("stance_within_one")))
    return _section("why", "What happened and why", claims,
                    "Each reply, why it was chosen over the alternatives, and what it noticed about you that turn.")


def considered_section(c: Ctx) -> dict[str, Any] | None:
    plans = [(e, p) for e, p in c.view.plans if p.get("candidates")]
    if not plans:
        return None
    out_by_plan = {e.payload.get("plan_event_id"): e for e in c.view.outputs if e.payload.get("engine") == "v2"}
    claims = []
    for ev, p in plans:
        n = c.tn.get(ev.turn_id or "")
        cands = p["candidates"]
        chosen = next((x for x in cands if x["move_id"] == p.get("move_id")), None)
        if chosen is None:
            why = "; ".join(sorted({x["why_not"] for x in cands if x.get("why_not")}))[:240]
            text = f"After your turn {n}, none of the {len(cands)} replies it weighed passed its own rules ({why}), so it gave a plain answer instead."
        else:
            others = [x for x in cands if x is not chosen]
            text = (f"After your turn {n}, it weighed {len(cands)} replies and chose to {_first_clause(chosen['does'])}: "
                    f"{_safe(chosen['point'])}")
            if others:
                text += " It passed over " + "; ".join(
                    f"“{_first_clause(x['does'])}”" + (f" ({x['why_not']})" if x.get("why_not") else " (it scored lower)") for x in others[:3]) + "."
        out = out_by_plan.get(ev.event_id)
        if out is not None and out.payload.get("think_ms") is not None:
            pace = out.payload.get("pacing") or {}
            hold = pace.get("reply_delay_ms", 0) / 1000
            think = out.payload["think_ms"] / 1000
            text += (f" It spent {think:.0f} s working it out and had chosen to hold the reply for {hold:.1f} s; the two overlap, "
                     f"so you waited about {max(think, hold):.0f} s.")
        lines, options = [], []
        for x in cands:
            pred = x.get("prediction") or {}
            options.append({"does": _first_clause(x["does"]), "point": _safe(x.get("point", "")), "chosen": x is chosen,
                            "allowed": bool(x.get("eligible", True)), "why_not": x.get("why_not") or "",
                            "stance": STANCE_WORDS.get(pred.get("stance_after"), "") if pred else "",
                            "reply": _safe(_excerpt(pred.get("reply", ""), 90)) if pred else "",
                            "backlash": round(pred.get("backlash", 0) * 100) if pred else None})
            pred = x.get("prediction")
            if pred:
                lines.append(f"{'CHOSEN: ' if x is chosen else ''}{_first_clause(x['does'])}. It predicted you would {STANCE_WORDS.get(pred.get('stance_after'), 'be hard to read')}"
                             f" and say something like “{_safe(_excerpt(pred.get('reply', ''), 90))}” (chance it put you off: {round(pred.get('backlash', 0) * 100)}%)."
                             + (f" Not allowed: {x['why_not']}." if not x.get("eligible") and x.get("why_not") else ""))
            else:
                lines.append(f"{_first_clause(x['does'])}. It could not predict your answer, so this was not an option.")
        claims.append(c.b.claim(text, [ev.event_id], "considered", list_title="Everything it weighed", list=lines,
                                suspicion=p.get("suspicion"), warmth=p.get("warmth"), phase=p.get("phase"),
                                turn=n, options=options))
    return _section("considered", "What it considered before each reply", claims,
                    "Before it answered, it wrote several possible replies, asked a second AI to imagine how you would react to each, "
                    "and sent the one it expected to work. These are the ones it weighed.")


# Fixed phrases for the two code-inferred traits (board.py). Shown only once a trait has moved off neutral,
# so a chat with no signal gets no invented read of the person. No model text.
_TRAIT_MOVED = 0.15
_TRAIT_PHRASES = (
    ("need_for_cognition", "likes to reason things through", "wants the short version"),
    ("need_for_consistency", "sticks to what they said", "revises easily"),
)


def _trait_clause(b: dict[str, Any]) -> str:
    reads = []
    for key, high, low in _TRAIT_PHRASES:
        v = b.get(key, 0.5)
        if abs(v - 0.5) >= _TRAIT_MOVED - 1e-9:  # tolerance: stored values are rounded, but older boards may carry float noise
            reads.append(high if v > 0.5 else low)
    if not reads:
        return ""
    return " It read you as someone who " + " and who ".join(reads) + " (a guess from your wording)."


def board_section(c: Ctx) -> dict[str, Any] | None:
    boards = c.view.boards
    if not boards:
        return None
    claims = []
    prev: dict[str, set[str]] = {k: set() for k, _ in _BOARD_LISTS}
    for ev, p in boards:
        b = p.get("board") or {}
        n = c.tn.get(ev.turn_id or "")
        new_lines, ids, notes = [], [ev.event_id], []
        for key, label in _BOARD_LISTS:
            now = {e["text"] for e in b.get(key, [])}
            for t in sorted(now - prev[key]):
                new_lines.append(f"{label}: {_safe(t)}")
                notes.append({"group": label, "text": _safe(t)})
            prev[key] = now
        feel = f"warmth {round(b.get('warmth', 0.5) * 100)}%, wariness {round(b.get('suspicion', 0.1) * 100)}%"
        if not new_lines and n and n > 1:
            continue  # nothing new this turn: the board is only shown when it learned something
        text = f"After your turn {n}, it added to its notes on you ({feel})." if new_lines else f"After your turn {n}, its notes on you were empty ({feel})."
        text += _trait_clause(b)
        claims.append(c.b.claim(text, ids, "board", list_title="What it wrote down", list=new_lines or ["nothing yet"],
                                warmth=b.get("warmth"), suspicion=b.get("suspicion"),
                                need_for_cognition=b.get("need_for_cognition"), need_for_consistency=b.get("need_for_consistency"), version=p.get("version"),
                                turn=n, notes=notes))
    return _section("board", "What it remembered about you", claims,
                    "Rien keeps a running note of what you care about, what you mentioned, what you objected to and how wary you seem. "
                    "Each line is in your own words and cites the turn it came from.")


def prediction_section(c: Ctx) -> dict[str, Any] | None:
    checks = [(e, p) for e, p in c.view.prediction_checks if p.get("comparable")]
    if not checks:
        return None
    plan_by_id = {e.event_id: p for e, p in c.view.plans}
    near = [(e, p) for e, p in checks if p.get("stance_within_one")]
    exact = [(e, p) for e, p in checks if p.get("stance_match")]
    claims = [c.b.claim(
        f"Its imagined version of you was right about where you stood (within one step) {len(near)} times out of {len(checks)}, "
        f"and exactly right {len(exact)} times. This is how well it could read you.",
        [e.event_id for e, _ in checks][:12], "prediction", checked=len(checks), within_one=len(near), exact=len(exact))]
    scored = []
    for e, p in checks:
        plan = plan_by_id.get(p.get("plan_event_id"), {})
        chosen = next((x for x in plan.get("candidates", []) if x["move_id"] == plan.get("move_id")), None)
        pred = (chosen or {}).get("prediction") or {}
        if pred.get("reply"):
            scored.append((p.get("reply_overlap", 0.0), e, p, pred))
    if scored:
        scored.sort(key=lambda x: -x[0])
        _, e, p, pred = scored[0]
        t = next((t for t in c.turns if t.turn_id == e.turn_id), None)
        claims.append(c.b.claim(
            f"Its closest guess about your next message (turn {c.tn.get(e.turn_id or '')}): it expected “{_safe(_excerpt(pred['reply'], 100))}”. "
            f"You wrote “{_excerpt(t.text, 100) if t else ''}”.", [e.event_id], "prediction",
            turn=c.tn.get(e.turn_id or ""), expected=_safe(_excerpt(pred["reply"], 100)), actual=_excerpt(t.text, 100) if t else ""))
    return _section("prediction", "How well it predicted you", claims,
                    "Rien checks its predictions against what you actually said, and uses the misses to adjust.")


def v2_sections(c: Ctx) -> list[dict[str, Any]]:
    if not (c.view.plans or c.view.boards):
        return []
    # `why` is the main page now (owner, 2026-11-24: "cant tell why the model did what it did"); `considered`, `board`
    # and `prediction` stay in the payload only as the detail the frontend folds under each why-card (reveal.ts), not
    # as pages of their own -- nothing is deleted, the old sections are just no longer shown at the top level.
    return [s for s in (why_section(c), considered_section(c), board_section(c), prediction_section(c)) if s and s["claims"]]


__all__ = ["v2_sections"]
