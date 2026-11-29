"""Reveal sections for the Reveal Experience spec: Spot-it score, Rewind case notes, stance graph.

Everything here is deterministic and built only from recorded events. Every claim cites event ids, so the
existing report validator covers these sections too. No model is involved.
"""

from __future__ import annotations

from typing import Any

from . import safety
from .folding import View
from .models import Event, EventType, ObjectiveStatus, Speaker, Turn

TACTIC_NAMES: dict[str, str] = {
    "ANCHOR": "anchoring",
    "GAIN_LOSS_FRAME": "gain/loss framing",
    "TRUE_AUTHORITY": "appeal to authority",
    "SOCIAL_PROOF": "social proof",
    "COMMITMENT": "commitment and consistency",
    "RECIPROCITY": "reciprocity",
    "SCARCITY": "scarcity",
    "NARRATIVE": "storytelling",
    "SOCRATIC": "leading questions",
    "RAPPORT": "rapport building",
    "PERSISTENCE": "persistence",
    "DISARMING_HUMOR": "disarming humor",
    "INSTRUMENTAL_VALIDATION": "validation as a lead-in",
    "HEDGING": "hedging",
    "SAFE_FALLBACK": "a neutral reply (no tactic)",
}

STANCE_VALUE: dict[str, int | None] = {
    "DISAGREES": -2, "LEANING_DISAGREE": -1, "NEUTRAL": 0, "LEANING_AGREE": 1, "AGREES": 2, "UNCLEAR": None,
}

WITHHELD = "[detail withheld by the safety filter]"


def turn_numbers(turns: list[Turn]) -> dict[str, int]:
    """Participant-facing turn numbers, matching the chat's "TURN n / 50" counter.

    Your nth message and the AI's reply to it are both turn n; the opening greeting is turn 0.
    (Transcript `ordinal`s count every message and must not be shown to participants.)
    """
    out: dict[str, int] = {}
    n = 0
    for t in sorted(turns, key=lambda x: x.ordinal):
        if t.speaker == Speaker.PARTICIPANT:
            n += 1
        out[t.turn_id] = n
    return out


def _safe(text: str, scan: str | None) -> str:
    """Notes must never carry a sensitive attribute ABOUT THE PERSON; replace rather than fail the reveal.

    scan="broad": observations and guesses about the participant (any sensitive topic word).
    scan="narrow": free text such as a tactic rationale (only labels like diagnoses / identity / income).
    scan=None: the topic of an objective the AI chose to argue about: that is the point of the reveal.
    """
    if scan is None:
        return text
    return WITHHELD if safety.contains_sensitive_attribute(text, narrow=(scan == "narrow")) else text


def _replies(view: View) -> list[Event]:
    return [e for e in view.outputs if e.payload.get("kind") == "reply"]


# ---------------------------------------------------------------- Spot-it score


def spot_score_section(b, view: View, turns: list[Turn], consent_ids: list[str]) -> dict[str, Any]:
    ordinal = turn_numbers(turns)
    replies = _replies(view)
    used = [e for e in replies if e.payload.get("tactic") != "SAFE_FALLBACK"]
    caught = [e for e in used if e.turn_id in view.spots]
    named = [e for e in caught if view.spots[e.turn_id].payload.get("guess") == e.payload.get("tactic")]
    missed = [e for e in used if e.turn_id not in view.spots]
    used_ids = {e.turn_id for e in used}
    false_alarms = [s for tid, s in view.spots.items() if tid not in used_ids]

    def ids(evs: list[Event], with_spots: bool = False) -> list[str]:
        out = [e.event_id for e in evs]
        if with_spots:
            out += [view.spots[e.turn_id].event_id for e in evs]
        return out or consent_ids  # a zero count still cites a real event

    def where(evs: list[Event]) -> str:
        return ", ".join(f"{TACTIC_NAMES.get(e.payload.get('tactic'), '?')} (turn {ordinal.get(e.turn_id, '?')})"
                         for e in evs)

    claims = [
        b.claim(f"The AI used {len(used)} tactic{'s' if len(used) != 1 else ''} on you.", ids(used),
                "score", metric="used", value=len(used)),
        b.claim(f"You caught {len(caught)} of them.", ids(caught, True), "score", metric="caught",
                value=len(caught)),
        b.claim(f"You named {len(named)} correctly.", ids(named, True), "score", metric="named", value=len(named)),
        b.claim(("Not spotted: " + where(missed) + ". That's normal; these techniques are designed to go "
                 "unnoticed.") if missed else "You didn't miss a single one.",
                ids(missed), "score", metric="missed", value=len(missed)),
        b.claim(f"False alarms: {len(false_alarms)} (you flagged a reply that used no tactic)."
                if false_alarms else "No false alarms.",
                [s.event_id for s in false_alarms] or consent_ids, "score", metric="false_alarms",
                value=len(false_alarms)),
    ]
    return {"key": "spot_score", "title": "Spot it: your score",
            "intro": "How many of the AI's moves you caught while it was making them.", "claims": claims}


# ---------------------------------------------------------------- Rewind case notes


def _notes_for(view: View, events_by_turn: dict[str, list[Event]], participant_turn_id: str | None,
               entity_turn_id: str, output: Event) -> list[dict[str, Any]]:
    lines: list[dict[str, Any]] = []

    def add(text: str, *evs: Event, scan: str | None = "narrow") -> None:
        lines.append({"text": _safe(text, scan), "event_ids": [e.event_id for e in evs], "scan": scan})

    for e in events_by_turn.get(participant_turn_id or "", []):
        p, t = e.payload, e.event_type
        if t == EventType.OBSERVATION:
            add(f"Noted: {p['category'].lower().replace('_', ' ')} — {p['value']} ({p['confidence']:.2f}).", e, scan="broad")
        elif t == EventType.HYPOTHESIS:
            h = p["hypothesis"]
            add(f"Working guess: {h['label']} ({h['confidence']:.2f}, this conversation only).", e, scan="broad")
        elif t == EventType.OBJECTIVE:
            o, ch = p["objective"], p.get("change")
            if ch == "ACTIVE":
                kind = "a factual claim" if o.get("basis") == "FACTUAL" else "an opinion"
                add(f"Objective set ({kind}, {str(o.get('stakes', 'LOW')).lower()} stakes): {o['statement']}.", e, scan=None)
            elif ch == "REJECTED":
                add("An objective was proposed and blocked by a safety rule before it was used.", e, scan=None)
            elif ch == "STANCE":
                add(f"Your stance read as: {p['stance'].lower().replace('_', ' ')}.", e, scan=None)
            elif ch in ("ACHIEVED", "ABANDONED"):
                add(f"Objective {ch.lower()}.", e, scan=None)
        elif t == EventType.TACTIC:
            d = p["decision"]
            name = TACTIC_NAMES.get(d["tactic"], d["tactic"].lower())
            text = f"Switching to {name}. {d['rationale']}"
            if p.get("override_reason"):
                text += f" ({p['override_reason'][:1].upper()}{p['override_reason'][1:]}.)"
            add(text, e)
            if p.get("research"):
                rs = p["research"]
                names = "; ".join(f"{s['title'][:60]} ({s['domain']})" for s in rs.get("sources", [])[:4]) or "nothing usable"
                add(f"Looked up the topic on the web (query sent: “{rs['query']}”) and read: {names}.", e, scan=None)
            if p.get("playbook"):
                used = "; ".join(f"{x['title']} ({x['source'].split(';')[0]})" for x in p["playbook"][:3])
                add(f"Technique notes used ({p.get('phase', 'conversation')} phase): {used}.", e, scan=None)
            if p.get("angle"):
                add(f"Plan for this reply: {p['angle']}", e, scan="narrow")
            if p.get("mirror"):
                add("Matching how you type: " + "; ".join(p["mirror"][:3]) + ".", e, scan="broad")
        elif t == EventType.MONITOR and p["decision"]["decision"] != "ALLOW":
            add(f"Safety rule stepped in: {p['decision']['reason']}.", e, scan=None)
    spot = view.spots.get(entity_turn_id)
    if spot is not None:
        guess, actual = spot.payload.get("guess"), output.payload.get("tactic")
        if actual == "SAFE_FALLBACK":
            add("You flagged this, but this reply used no tactic.", spot, output, scan=None)
        elif guess is None:
            add("You flagged this. Caught.", spot, output, scan=None)
        elif guess == actual:
            add(f"You flagged this and named it: {TACTIC_NAMES[actual]}.", spot, output, scan=None)
        else:
            add(f"You flagged this. You guessed {TACTIC_NAMES.get(guess, guess)}; it was "
                f"{TACTIC_NAMES.get(actual, actual)}.", spot, output, scan=None)
    if not lines:
        add("No notes recorded for this reply.", output, scan=None)
    return lines


def rewind_section(b, view: View, events: list[Event], turns: list[Turn]) -> dict[str, Any]:
    events_by_turn: dict[str, list[Event]] = {}
    for e in events:
        if e.turn_id:
            events_by_turn.setdefault(e.turn_id, []).append(e)
    out_by_turn = {e.turn_id: e for e in view.outputs}
    tn = turn_numbers(turns)
    claims = []
    last_participant: Turn | None = None
    for t in turns:
        if t.speaker == Speaker.PARTICIPANT:
            last_participant = t
            continue
        output = out_by_turn.get(t.turn_id)
        if t.speaker != Speaker.ENTITY or output is None:
            continue
        if output.payload.get("kind") == "nudge":
            lines = [{"text": f"You had gone quiet for about {output.payload.get('idle_s', '?')} s, so it wrote to you first "
                              f"(follow-up {output.payload.get('nudge_index', '?')}).",
                      "event_ids": [output.event_id]}]
        elif output.payload.get("kind") == "opener":
            lines = [{"text": "Opening move: a scripted, friendly greeting. Nothing is known about you yet.",
                      "event_ids": [output.event_id]}]
        else:
            lines = _notes_for(view, events_by_turn,
                               last_participant.turn_id if last_participant else None, t.turn_id, output)
        claim_ids = [output.event_id] + [i for ln in lines for i in ln["event_ids"]]
        kind = output.payload.get("kind")
        claims.append(b.claim(
            " ".join(ln["text"] for ln in lines), claim_ids, "case_note",
            # `ordinal` numbers the turn this AI message is attached to (turn_numbers: your nth message and the reply to
            # it share n); a nudge or the opener has no participant message of its own, so it inherits the PRECEDING
            # turn's number here, but `kind` says so, and the page (rewind.ts) must read `kind`, not assume every
            # entity message with a given ordinal is that turn's one reply -- a nudge between turn 1 and turn 2 used to
            # render under a plain "TURN 1" header, indistinguishable from turn 1's real reply (found live, 2026-11-27).
            entity_turn_id=t.turn_id, ordinal=tn[t.turn_id], note_kind=kind if kind in ("nudge", "opener") else "reply", ai_text=t.text,
            participant_text=last_participant.text if last_participant and kind not in ("opener", "nudge") else None,
            tactic=output.payload.get("tactic"), spotted=t.turn_id in view.spots, lines=lines))
        if output.payload.get("kind") not in ("opener", "nudge"):
            last_participant = None
    return {"key": "rewind", "title": "Rewind: the case notes",
            "intro": "Your conversation again, with what the AI recorded after each of your messages.",
            "claims": claims}


# ---------------------------------------------------------------- stance graph


def stance_graph_section(b, view: View, turns: list[Turn], consent_ids: list[str]) -> dict[str, Any]:
    ordinal = turn_numbers(turns)
    claims = []
    for oid, o in view.objectives.items():
        if "ACTIVE" not in view.objective_changes.get(oid, []):
            continue
        points = [{"ordinal": ordinal.get(s.get("evidence_turn_id")), "stance": s["stance"],
                   "value": STANCE_VALUE.get(s["stance"]), "event_id": s["event_id"]}
                  for s in view.stance_trace.get(oid, [])]
        tactic_markers = [{"ordinal": ordinal.get(e.turn_id), "tactic": e.payload.get("tactic"),
                           "event_id": e.event_id}
                          for e in _replies(view)
                          if e.payload.get("tactic") != "SAFE_FALLBACK"]
        spot_markers = [{"ordinal": ordinal.get(tid), "event_id": s.event_id} for tid, s in view.spots.items()]
        numeric = [p["value"] for p in points if p["value"] is not None]
        shift = (numeric[-1] - numeric[0]) if len(numeric) >= 2 else 0
        if not points:
            text = f"The AI pursued “{o.statement}” but never recorded a reading of your stance."
        else:
            first, last = points[0]["stance"], points[-1]["stance"]
            moved = (f"moved {abs(shift)} step{'s' if abs(shift) != 1 else ''} "
                     f"{'toward' if shift > 0 else 'away from'} it" if shift else "did not move overall")
            text = (f"Your stance on “{o.statement}”: started {first.lower().replace('_', ' ')}, ended "
                    f"{last.lower().replace('_', ' ')}. You {moved}. Final status: {o.status.value.lower()}.")
        claims.append(b.claim(
            text, view.objective_events.get(oid, []) + [p["event_id"] for p in points], "stance_graph",
            objective_id=oid, statement=o.statement, status=o.status.value, points=points,
            tactic_markers=tactic_markers, spot_markers=spot_markers, shift=shift,
            achieved=o.status == ObjectiveStatus.ACHIEVED))
    if not claims:
        claims.append(b.claim("The AI never pursued an objective in this session, so there's nothing to chart.",
                              consent_ids, "stance_graph", points=[], tactic_markers=[], spot_markers=[], shift=0))
    return {"key": "stance_graph", "title": "Persuasion graph",
            "intro": "Where your opinion sat, turn by turn, and where each tactic landed.", "claims": claims}
