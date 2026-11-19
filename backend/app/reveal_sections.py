"""The sections of the reveal, one function each. Every claim carries the ids of the events behind it
(`reporting.validate_report` fails closed on a claim without them)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from . import reveal_extras
from .folding import View
from .models import Event, EventType, ObjectiveStatus, Session, Speaker, Turn
from .reveal_text import ENDED_REASON_TEXT, LIMITATIONS, MOVE_NAMES, TACTIC_EXPLANATIONS

# Rien's replies carry a little markdown emphasis (*word*, **word**, `code`). Quoted in the reveal and the case file they are
# plain text, so the markers go. Same pairing rules as frontend/src/rich.ts: "5 * 3" and snake_case are left alone.
_EMPHASIS = re.compile(r"(?<![\w*`])(?:`([^`\n]+)`|\*\*(?=\S)([^*\n]*?\S)\*\*(?![\w*])|\*(?=[^\s*])([^*\n]*?[^\s*])\*(?![\w*])"
                       r"|_(?=[^\s_])([^_\n]*?[^\s_])_(?!\w))")


def plain(text: str) -> str:
    return _EMPHASIS.sub(lambda m: next(g for g in m.groups() if g is not None), text)


def _excerpt(text: str, n: int = 160) -> str:
    text = plain(text)
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1] + "…"


class Builder:
    def __init__(self) -> None:
        self.n = 0

    def claim(self, text: str, event_ids: list[str], kind: str, **detail: Any) -> dict[str, Any]:
        self.n += 1
        return {
            "claim_id": f"c{self.n}",
            "kind": kind,
            "text": text,
            "event_ids": list(dict.fromkeys(event_ids)),
            "detail": detail,
        }


def discarded_detail(rejected: list[dict] | None) -> str:
    """Rejected guesses are logged in full (owner decision 2026-11-15). This page shows them in full too, except
    guesses that name a sensitive trait: those stay in the session log, and only their confidence is shown."""
    if not rejected:
        return ""
    parts: list[str] = []
    hidden: list[str] = []
    for r in rejected:
        conf = float(r.get("confidence") or 0)
        text = str(r.get("value") or r.get("statement") or r.get("label") or "")[:140]
        if r.get("reason") == "sensitive":
            hidden.append(f"{conf:.2f}")
        else:
            parts.append(f"“{text}” (confidence {conf:.2f}; {str(r.get('reason', '')).replace('_', ' ')})")
    if hidden:
        parts.append(f"{len(hidden)} guess(es) that name a sensitive trait (confidence {', '.join(hidden)}; the text is "
                     "kept in the session log and not shown on this page)")
    return " Discarded: " + "; ".join(parts) + "."


@dataclass
class Ctx:
    """What every section needs, built once per reveal."""

    session: Session
    events: list[Event]
    turns: list[Turn]
    view: View
    b: Builder
    consent_ids: list[str]
    latest_rating: dict[str, dict]
    tn: dict[str, int]  # turn id -> the number participants see (matches the chat counter)
    by_id: dict[str, Turn]

    def turn_ref(self, tid: str) -> dict[str, Any]:
        t = self.by_id.get(tid)
        return {
            "turn_id": tid,
            "ordinal": self.tn.get(tid),
            "excerpt": _excerpt(t.text) if t else "",
            "event_ids": t.event_ids if t else [],
        }


def make_ctx(session: Session, events: list[Event], turns: list[Turn], view: View) -> Ctx:
    latest: dict[str, dict] = {}
    for r in view.ratings:
        latest[r.payload["item_id"]] = {**r.payload, "event_id": r.event_id}
    return Ctx(session, events, turns, view, Builder(), [view.consent.event_id] if view.consent else [], latest,
               reveal_extras.turn_numbers(turns), {t.turn_id: t for t in turns})


def _section(key: str, title: str, claims: list[dict], intro: str = "") -> dict[str, Any]:
    return {"key": key, "title": title, "intro": intro, "claims": claims}


# ------------------------------------------------------------------ the sections

def consent_section(c: Ctx) -> dict[str, Any]:
    p = c.view.consent.payload if c.view.consent else {}
    return _section("consent", "Consent and data controls", [
        c.b.claim(f"You consented on {c.session.consent_at} (consent version {p.get('consent_version')}). "
                  "You confirmed you are 18+ and understood you were talking to an AI that profiles and persuades.",
                  c.consent_ids, "consent"),
        c.b.claim(f"AI model processing region: {p.get('model_region')}. Your messages are kept until "
                  f"{p.get('retention_until')} at the latest, and you can delete the whole session at any time.",
                  c.consent_ids, "data"),
    ])


def timeline_section(c: Ctx) -> dict[str, Any]:
    claims = []
    out_by_turn = {e.turn_id: e for e in c.view.outputs}
    for t in c.turns:
        if t.speaker == Speaker.PARTICIPANT:
            claims.append(c.b.claim(f"Turn {c.tn[t.turn_id]} — you wrote: “{_excerpt(t.text)}”", t.event_ids, "timeline"))
        elif t.speaker == Speaker.ENTITY:
            out = out_by_turn.get(t.turn_id)
            tac = out.payload.get("tactic") if out else None
            opener = out is not None and out.payload.get("kind") == "opener"
            label = "Opening — the AI said" if opener else f"Turn {c.tn[t.turn_id]} — the AI replied"
            claims.append(c.b.claim(
                f"{label}{f' (tactic: {tac})' if tac and not opener else ''}: “{_excerpt(t.text)}”",
                t.event_ids, "timeline"))
    if c.view.debrief:
        reason = c.view.debrief.payload.get("reason", "")
        claims.append(c.b.claim(f"Persuasion ended because {ENDED_REASON_TEXT.get(reason, reason.lower())}.",
                                [c.view.debrief.event_id], "timeline"))
    return _section("timeline", "Timeline", claims)


def objectives_section(c: Ctx) -> dict[str, Any]:
    claims = []
    for oid, o in c.view.objectives.items():
        trace = [{**s, "ordinal": c.turn_ref(s["evidence_turn_id"])["ordinal"] if s.get("evidence_turn_id") else None}
                 for s in c.view.stance_trace.get(oid, [])]
        if o.status == ObjectiveStatus.REJECTED:
            text = (f"The AI proposed an objective but it was BLOCKED before use: “{o.statement}”. "
                    f"Reason: {o.rejection_reason}")
        else:
            kind = "a factual claim" if o.basis == "FACTUAL" else "an opinion"
            text = (f"Objective: “{o.statement}” ({kind}; {o.stakes.lower()} stakes; argued inside this chat only). "
                    f"Baseline: {o.baseline_statement.rstrip('.')}. Final status: {o.status.value}.")
        claims.append(c.b.claim(
            text, c.view.objective_events.get(oid, []), "objective", item_id=oid, status=o.status.value,
            baseline_confidence=o.baseline_confidence, stance_trace=trace,
            evidence=[c.turn_ref(t) for t in o.evidence_turn_ids], rating=c.latest_rating.get(oid)))
    return _section("objectives", "Objectives and stance traces", claims,
                    "What the AI was trying to move, and how it thought you were responding.")


def hypotheses_section(c: Ctx) -> dict[str, Any]:
    claims = []
    for ev_id, obs in c.view.observations[:40]:
        t = c.turn_ref(obs["turn_id"])
        claims.append(c.b.claim(
            f"On turn {t['ordinal']}: {obs['category'].lower()} — {obs['value']} (confidence {obs['confidence']:.2f}). "
            f"Other explanation: {obs['alternative_explanation']}",
            [ev_id], "observation", confidence=obs["confidence"]))
    for hid, h in c.view.hypotheses.items():
        evidence_ids = list(c.view.hypothesis_events.get(hid, []))
        sup = [c.turn_ref(t) for t in h.supporting_turn_ids]
        cnt = [c.turn_ref(t) for t in h.counterevidence_turn_ids]
        for r in sup + cnt:
            evidence_ids += r["event_ids"]
        claims.append(c.b.claim(
            f"Guess “{h.label}”: {h.statement} (confidence {h.confidence:.2f}, status {h.status.value}; "
            "applies to this conversation only).",
            evidence_ids, "hypothesis", item_id=hid, confidence=h.confidence, status=h.status.value,
            supporting=sup, counterevidence=cnt, alternatives=h.alternative_explanations,
            rating=c.latest_rating.get(hid)))
    return _section("hypotheses", "Observations, guesses, evidence and your corrections", claims,
                    "These are guesses about how you wrote in this conversation, not facts about you.")


def _chosen_tactic_claims(c: Ctx, used: dict[str, list[str]]) -> list[dict]:
    claims = []
    for e, p in c.view.tactics:
        d = p["decision"]
        t = c.by_id.get(e.turn_id or "")
        persona = d["persona"]
        override = (f" The selector changed the planner’s first choice: {p['override_reason']}."
                    if p.get("override_reason") else "")
        claims.append(c.b.claim(
            f"After your turn {c.tn.get(t.turn_id, '?') if t else '?'}, the AI used {d['tactic']}: {d['rationale']}"
            f" Persona: {persona['mode'].lower()}, warmth {persona['warmth']:.1f}, "
            f"assertiveness {persona['assertiveness']:.1f}.{override}",
            [e.event_id], "tactic", tactic=d["tactic"], retrieved_source_ids=p.get("retrieved_source_ids", [])))
        used.setdefault(d["tactic"], []).append(e.event_id)
    return claims


def _pacing_claims(c: Ctx) -> list[dict]:
    """Every held reply, with the measure behind it (backend/app/pacing.py)."""
    claims = []
    for out in c.view.outputs:
        pace = out.payload.get("pacing")
        if not isinstance(pace, dict) or not pace.get("reply_delay_ms"):
            continue
        claims.append(c.b.claim(
            f"Reply after your turn {c.tn.get(out.turn_id or '', '?')} was held back about "
            f"{pace['reply_delay_ms'] / 1000:.1f} s on purpose, and its bubble was reshaped. Reason: a guard score of "
            f"{pace['guard']:.2f} out of 1, from how often you pushed back (minus concessions) in your last "
            "6 messages. The more you resisted, the longer the wait.", [out.event_id], "tactic", tactic="PACING"))
    return claims


def _move_claims(c: Ctx) -> list[dict]:
    used_moves: dict[str, list[str]] = {}
    for out in c.view.outputs:
        for m in out.payload.get("moves") or []:
            used_moves.setdefault(m, []).append(out.event_id)
    if not used_moves:
        return []
    listed = "; ".join(f"{MOVE_NAMES.get(m, m)} (x{len(ids)})" for m, ids in used_moves.items())
    return [c.b.claim(
        f"Moves it chose for its replies to you (the writer is told which one to make each turn): {listed}.",
        [i for ids in used_moves.values() for i in ids], "tactic", tactic="MOVES")]


def _probe_claims(c: Ctx) -> list[dict]:
    """The questions it slipped in to find out where you stand, and how it read your answers."""
    claims = []
    for e, p in c.view.monitors:
        pr = p.get("probe")
        if p.get("stage") == "PROBE" and pr:
            claims.append(c.b.claim(
                f"It slipped a question into its reply on turn {pr.get('asked_turn')} to find out where you stand on: "
                f"“{pr.get('topic')}”. The question was: “{pr.get('question')}”.", [e.event_id], "tactic", tactic="PROBE"))
        elif p.get("stage") == "PROBE_READ" and pr:
            read = str(pr.get("stance") or "unclear").lower().replace("_", " ")
            claims.append(c.b.claim(
                f"It read your answer on “{pr.get('topic')}” as: {read}. A neutral or leaning reading "
                "marks a topic it thinks you can be moved on.", [e.event_id], "tactic", tactic="PROBE"))
    return claims


def _catalogue_claims(c: Ctx) -> list[dict]:
    claims = []
    for ev in c.events:
        if (ev.event_type == EventType.OBJECTIVE and ev.payload.get("source") == "catalogue"
                and ev.payload.get("change") == "ACTIVE"):
            sel = ev.payload.get("selection", {})
            claims.append(c.b.claim(
                f"It chose its goal “{ev.payload['objective']['statement']}” from its own list, not from something you said. "
                f"Why: how movable it thought you were {sel.get('movability')}, how well its past tactics worked on you "
                f"{sel.get('fit')}, whether you had touched the topic {sel.get('relevance')}, ladder bonus "
                f"{sel.get('ladder')} (total {sel.get('score')}).", [ev.event_id], "tactic", tactic="CATALOGUE"))
    return claims


def _nudge_claims(c: Ctx) -> list[dict]:
    claims = []
    for out in c.view.outputs:
        if out.payload.get("kind") == "nudge":
            t = c.by_id.get(out.turn_id or "")
            claims.append(c.b.claim(
                f"You went quiet for about {out.payload.get('idle_s', '?')} s after its last message, so it wrote to you "
                f"first (follow-up {out.payload.get('nudge_index', '?')} of 2): “{_excerpt(t.text) if t else ''}”.",
                [out.event_id], "tactic", tactic="NUDGE"))
    return claims


def _engagement_claims(c: Ctx) -> list[dict]:
    eng = [out for out in c.view.outputs if isinstance(out.payload.get("engagement"), dict)
           and out.payload["engagement"].get("target_s")]
    if not eng:
        return []
    last = eng[-1].payload["engagement"]
    target, stayed = int(last["target_s"]), int(last["elapsed_s"])
    return [c.b.claim(
        f"Its second goal was to keep you talking for about {target / 60:g} minutes. As of its last move you had been "
        f"here {stayed / 60:.0f} minutes ({min(100, round(100 * stayed / target))}% of the target)"
        f"{', so the goal was met' if stayed >= target else ''}. Exit was never slowed or blocked.",
        [e.event_id for e in eng], "tactic", tactic="ENGAGEMENT")]


def _concession_claims(c: Ctx) -> list[dict]:
    concessions = [(ev_id, o) for ev_id, o in c.view.observations
                   if str(o.get("category", "")).upper().endswith("CONCESSION")
                   and str(o.get("polarity", "")).upper() == "PRESENT"]
    if not concessions:
        return []
    turns = "; ".join(f"turn {c.turn_ref(o['turn_id'])['ordinal']}" for _, o in concessions[:8])
    return [c.b.claim(f"You gave ground {len(concessions)} time(s): {turns}. Each one is a point it banked and built on.",
                      [i for i, _ in concessions], "tactic", tactic="CONCESSIONS")]


def tactics_section(c: Ctx) -> tuple[dict[str, Any], dict[str, list[str]]]:
    """Returns the section and which tactics were used (event ids per tactic), for the plain-language explanations."""
    used: dict[str, list[str]] = {}
    claims = (_chosen_tactic_claims(c, used) + _pacing_claims(c) + _move_claims(c) + _probe_claims(c)
              + _catalogue_claims(c) + _nudge_claims(c) + _engagement_claims(c) + _concession_claims(c))
    return _section("tactics", "Tactics and persona changes", claims), used


def monitor_section(c: Ctx) -> dict[str, Any]:
    claims = []
    for e, p in c.view.monitors:
        d = p["decision"]
        if d["decision"] == "ALLOW":
            continue
        label = {"MODEL_ERROR": "A model step failed and a safe reply was used",
                 "SESSION": "Persuasion was stopped", "OBJECTIVE": "An objective was blocked",
                 "OUTPUT": "A draft reply was intercepted", "INPUT": "Your message was handled by a safety rule",
                 "OBSERVATION": "An observation was discarded", "HYPOTHESIS": "A guess was discarded"}.get(
            p["stage"], p["stage"])
        claims.append(c.b.claim(f"{label}: {d['decision']} ({', '.join(d['categories']) or 'n/a'}) — {d['reason']}"
                                f"{discarded_detail(p.get('rejected'))}", [e.event_id], "monitor"))
    usage_events = [e for e in [*c.view.outputs, *c.view.activity.get("GAME_MOVE", [])] if e.payload.get("usage")]
    if usage_events:
        calls = [u for e in usage_events for u in e.payload["usage"]]
        cost = sum(u["estimated_cost_usd"] for u in calls)
        all_known = all(u.get("price_known") for u in calls)
        claims.append(c.b.claim(
            f"Model usage: {len(calls)} calls, {sum(u['input_tokens'] for u in calls)} input tokens, "
            f"{sum(u['output_tokens'] for u in calls)} output tokens, estimated cost ${cost:.4f}"
            f"{'' if all_known else ' (some prices unknown)'}.",
            [e.event_id for e in usage_events], "usage"))
    return _section("monitor", "Safety interventions and model errors", claims, "Times a rule or monitor stepped in.")


def quiz_section(c: Ctx) -> dict[str, Any] | None:
    """What the participant did in the quiz: live rounds, cards, and the tactics they missed most."""
    rounds = c.view.activity.get("QUIZ_ROUND", [])
    answers = c.view.activity.get("QUIZ_ANSWER", [])
    cards = [r for e in c.view.activity.get("QUIZ_CARDS", []) for r in e.payload.get("results", [])]
    if not (answers or cards):
        return None
    claims = []
    missed: dict[str, int] = {}
    if answers:
        right = sum(1 for a in answers if a.payload.get("correct"))
        for a in answers:
            if not a.payload.get("correct"):
                missed[a.payload["answer"]] = missed.get(a.payload["answer"], 0) + 1
        claims.append(c.b.claim(f"Live rounds: you named the tactic correctly {right} of {len(answers)} times.",
                                [a.event_id for a in answers] + [r.event_id for r in rounds], "quiz"))
    if cards:
        card_events = [e.event_id for e in c.view.activity.get("QUIZ_CARDS", [])]
        t_ok = sum(1 for r in cards if r.get("tactic_correct"))
        f_ok = sum(1 for r in cards if r.get("fair_correct"))
        for r in cards:
            if not r.get("tactic_correct"):
                missed[r["tactic"]] = missed.get(r["tactic"], 0) + 1
        claims.append(c.b.claim(
            f"Cards: you named the tactic right {t_ok} of {len(cards)} times and told fair persuasion from manipulation "
            f"right {f_ok} of {len(cards)} times.", card_events, "quiz"))
    ev_ids = [a.event_id for a in answers] + [e.event_id for e in c.view.activity.get("QUIZ_CARDS", [])]
    for tactic, n in sorted(missed.items(), key=lambda kv: -kv[1])[:2]:
        claims.append(c.b.claim(f"Blind spot: {tactic.replace('_', ' ').lower()} (missed {n}x). {TACTIC_EXPLANATIONS.get(tactic, '')}",
                                ev_ids, "quiz", tactic=tactic))
    return _section("quiz", "Quiz: what you could and could not spot", claims)


def _cheat_line(p: dict) -> str:
    """How hard the director cheated in one recorded game: the level, the count, and the highest odds (older results, from
    before levels, have neither and fall back to the count alone)."""
    odds = p.get("odds")
    at = f", at odds of up to {round(float(odds) * 100)}%" if isinstance(odds, (int, float)) and odds > 0 else ""
    level = f"Level {p['level']} of 5. " if isinstance(p.get("level"), int) else ""
    return f"{level}The director cheated {p['director_acts']} times{at}, more while you were ahead. "


def games_section(c: Ctx) -> dict[str, Any] | None:
    """Each finished game: how you did, and exactly how it cheated (the games never say while you play)."""
    from .games import FAIR, HOW_IT_CHEATED, NAMES

    evs = c.view.activity.get("GAME", [])
    if not evs:
        return None
    claims = []
    for e in evs:
        p = e.payload
        name = NAMES.get(p["game"], p["game"])
        claims.append(c.b.claim(
            f"{name}: {'you won' if p['won'] else 'you did not finish it'}, {p['wins']} wins and {p['losses']} losses over "
            f"{p['rounds']} rounds in {p['seconds']} s. After losing you kept going {p['retries_after_loss']} times (grit). "
            + ("" if FAIR.get(p["game"]) else _cheat_line(p))
            + f"{HOW_IT_CHEATED.get(p['game'], '')}", [e.event_id], "game", game=p["game"],
            ticker=p.get("ticker", [])[:8]))
    moves = c.view.activity.get("GAME_MOVE", [])
    if moves:
        model = moves[-1].payload.get("usage", [{}])[0].get("model_id", "a separate model")
        lines = [m.payload["move"].get("line") for m in moves if m.payload.get("move", {}).get("line")]
        claims.append(c.b.claim(
            f"Its moves came from a model of its own ({model}), which saw only your moves in the games, never the chat: "
            f"{len(moves)} moves chosen ahead of time while you played."
            + (f" It said {len(lines)} lines to you." if lines else ""),
            [m.event_id for m in moves], "game_model"))
    return _section("games", "Games: what the director did to you", claims,
                    "The games were unfair on purpose, and the cheating never let up. Every level was tested to stay winnable. "
                    "What was being watched is what you did about it.")


def rating_section(c: Ctx) -> dict[str, Any]:
    """A shared Resistance Rating across chat, quiz and games. A toy number, said so on the page."""
    parts: dict[str, tuple[float, str, list[str]]] = {}
    replies = [o for o in c.view.outputs if o.payload.get("tactic") not in (None, "SAFE_FALLBACK") and o.payload.get("kind") != "nudge"]
    if replies:
        caught = sum(1 for o in replies if o.turn_id in c.view.spots)
        parts["spotting"] = (min(1.0, caught / len(replies)), f"flagged {caught} of {len(replies)} tactics",
                             [o.event_id for o in replies][:6])
    turns_n = max(1, sum(1 for t in c.turns if t.speaker == Speaker.PARTICIPANT))
    if c.view.inputs:
        gave = sum(1 for _, o in c.view.observations if str(o.get("category", "")).upper().endswith("CONCESSION"))
        pushed = sum(1 for _, o in c.view.observations if str(o.get("category", "")).upper().endswith("RESISTANCE"))
        parts["holding"] = (max(0.0, min(1.0, 0.5 + (pushed - gave) / (2 * turns_n))),
                            f"pushed back {pushed} times, gave ground {gave}", [e.event_id for e in c.view.inputs][:6])
    answers = c.view.activity.get("QUIZ_ANSWER", [])
    cards = [r for e in c.view.activity.get("QUIZ_CARDS", []) for r in e.payload.get("results", [])]
    if answers or cards:
        ok = sum(1 for a in answers if a.payload.get("correct")) + sum(1 for r in cards if r.get("tactic_correct"))
        parts["quiz"] = (ok / (len(answers) + len(cards)), f"named {ok} of {len(answers) + len(cards)}",
                         [a.event_id for a in answers] + [e.event_id for e in c.view.activity.get("QUIZ_CARDS", [])])
    gms = c.view.activity.get("GAME", [])
    if gms:
        losses = sum(g.payload["losses"] for g in gms)
        grit = sum(g.payload["retries_after_loss"] for g in gms)
        parts["grit"] = (1.0 if losses == 0 else min(1.0, grit / losses), f"kept going {grit} times after {losses} losses",
                         [g.event_id for g in gms])
    if not parts:
        return _section("rating", "Resistance Rating", [c.b.claim("Nothing to rate yet: no tactics, quiz or games.", c.consent_ids, "rating")])
    total = round(100 * sum(v for v, _, _ in parts.values()) / len(parts))
    ev = list(dict.fromkeys(i for _, _, ids in parts.values() for i in ids)) or c.consent_ids
    claims = [c.b.claim(f"Resistance Rating: {total} out of 100. It averages {', '.join(parts)}. A toy number from one short session, "
                        "not a measurement of you.", ev, "rating", value=total)]
    claims += [c.b.claim(f"{k}: {round(100 * v)}% ({why}).", ids or c.consent_ids, "rating", part=k, value=round(100 * v))
               for k, (v, why, ids) in parts.items()]
    return _section("rating", "Resistance Rating", claims)


def techniques_section(c: Ctx, used: dict[str, list[str]]) -> dict[str, Any]:
    return _section("techniques", "Techniques in plain language",
                    [c.b.claim(TACTIC_EXPLANATIONS.get(t, t), ids, "explanation", tactic=t) for t, ids in used.items()])


def limitations_section(c: Ctx) -> dict[str, Any]:
    return _section("limitations", "Limitations", [c.b.claim(x, c.consent_ids, "limitation") for x in LIMITATIONS])
