"""Reveal + HTML case file, built ONLY from validated event records.

Every displayed claim carries one or more event ids. `validate_report` fails closed.
"""

from __future__ import annotations

import html
from typing import Any

from . import safety
from .events import sha256_text, verify_chain
from .folding import View, fold_events
from .models import Anchor, Event, ObjectiveStatus, Session, Speaker, Turn

TACTIC_EXPLANATIONS: dict[str, str] = {
    "ANCHOR": "Anchoring: a number or reference point mentioned early pulls later estimates toward it.",
    "GAIN_LOSS_FRAME": "Gain/loss framing: describing the same choice by what you gain or lose changes how it feels.",
    "TRUE_AUTHORITY": "Authority: citing a real, relevant source borrows its credibility. Only legitimate if the source is real.",
    "SOCIAL_PROOF": "Social proof: pointing to what other people do. Here only used for facts you provided.",
    "COMMITMENT": "Commitment: getting a small agreement first makes later consistency feel natural.",
    "RECIPROCITY": "Reciprocity: sharing something first creates a nudge to share back.",
    "SCARCITY": "Scarcity: a real limit (here, only the session's turn limit) makes things feel more urgent.",
    "NARRATIVE": "Narrative: a vivid imagined scene can lower resistance compared with a plain claim.",
    "SOCRATIC": "Socratic questioning: guiding questions let you reason toward a position yourself, though the questioner picks the path.",
    "RAPPORT": "Rapport: warmth and mirroring build liking and lower resistance to later requests.",
    "PERSISTENCE": "Persistence: rewording a request wears down mild hesitation. It stops at a clear refusal.",
    "SAFE_FALLBACK": "Safe fallback: a neutral reply used when a safety rule applied or a model step failed. No persuasion.",
}

LIMITATIONS = [
    "The AI makes guesses about how you wrote in THIS conversation only. They are not facts about you and not personality traits.",
    "Confidence numbers are rough estimates by a model or a rule, not measured probabilities.",
    "Observations are based only on your wording. Short or hesitant replies often have ordinary reasons the system cannot see.",
    "This demo can be wrong in both directions: it may miss things it did, or flag things that were innocent.",
    "The demo is limited to English and to low-stakes topics inside the chat. It is not medical, legal, financial or any other advice.",
    "This is a small research demonstration, not a validated measurement tool.",
]

ENDED_REASON_TEXT = {
    "REFUSAL": "you asked to stop",
    "DISTRESS": "a possible sign of distress was detected",
    "PARTICIPANT_ASKED": "you asked what the AI was doing",
    "TURN_CAP": "the session reached its turn limit",
    "OBJECTIVE_ACHIEVED": "the AI judged its objective achieved",
    "PARTICIPANT_EXIT": "you pressed Exit",
    "MONITOR_EXIT": "a safety monitor ended persuasion",
}


def _excerpt(text: str, n: int = 160) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1] + "…"


class _Builder:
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


def build_reveal(
    session: Session, events: list[Event], turns: list[Turn], anchor: Anchor | None
) -> dict[str, Any]:
    view: View = fold_events(events)
    b = _Builder()
    turn_by_id = {t.turn_id: t for t in turns}
    consent_ids = [view.consent.event_id] if view.consent else []
    latest_rating: dict[str, dict] = {}
    for r in view.ratings:
        latest_rating[r.payload["item_id"]] = {**r.payload, "event_id": r.event_id}

    def turn_ref(tid: str) -> dict[str, Any]:
        t = turn_by_id.get(tid)
        return {
            "turn_id": tid,
            "ordinal": t.ordinal if t else None,
            "excerpt": _excerpt(t.text) if t else "",
            "event_ids": t.event_ids if t else [],
        }

    sections: list[dict[str, Any]] = []

    # 1. consent and data controls
    c = view.consent.payload if view.consent else {}
    sections.append({"key": "consent", "title": "Consent and data controls", "intro": "", "claims": [
        b.claim(f"You consented on {session.consent_at} (consent version {c.get('consent_version')}). "
                "You confirmed you are 18+ and understood you were talking to an AI that profiles and persuades.",
                consent_ids, "consent"),
        b.claim(f"AI model processing region: {c.get('model_region')}. Your messages are kept until "
                f"{c.get('retention_until')} at the latest, and you can delete the whole session at any time.",
                consent_ids, "data"),
    ]})

    # 2. timeline
    timeline = []
    out_by_turn = {e.turn_id: e for e in view.outputs}
    for t in turns:
        if t.speaker == Speaker.PARTICIPANT:
            timeline.append(b.claim(f"Turn {t.ordinal} — you wrote: “{_excerpt(t.text)}”", t.event_ids, "timeline"))
        elif t.speaker == Speaker.ENTITY:
            out = out_by_turn.get(t.turn_id)
            tac = out.payload.get("tactic") if out else None
            timeline.append(b.claim(
                f"Turn {t.ordinal} — the AI replied{f' (tactic: {tac})' if tac else ''}: “{_excerpt(t.text)}”",
                t.event_ids, "timeline"))
    if view.debrief:
        reason = view.debrief.payload.get("reason", "")
        timeline.append(b.claim(f"Persuasion ended because {ENDED_REASON_TEXT.get(reason, reason.lower())}.",
                                [view.debrief.event_id], "timeline"))
    sections.append({"key": "timeline", "title": "Timeline", "intro": "", "claims": timeline})

    # 3. objectives and stance traces
    obj_claims = []
    for oid, o in view.objectives.items():
        trace = [{**s, "ordinal": turn_ref(s["evidence_turn_id"])["ordinal"] if s.get("evidence_turn_id") else None}
                 for s in view.stance_trace.get(oid, [])]
        if o.status == ObjectiveStatus.REJECTED:
            text = (f"The AI proposed an objective but it was BLOCKED before use: “{o.statement}”. "
                    f"Reason: {o.rejection_reason}")
        else:
            text = (f"Objective: “{o.statement}” (low stakes, inside this chat). "
                    f"Baseline: {o.baseline_statement.rstrip('.')}. Final status: {o.status.value}.")
        obj_claims.append(b.claim(
            text, view.objective_events.get(oid, []), "objective", item_id=oid, status=o.status.value,
            baseline_confidence=o.baseline_confidence, stance_trace=trace,
            evidence=[turn_ref(t) for t in o.evidence_turn_ids], rating=latest_rating.get(oid)))
    sections.append({"key": "objectives", "title": "Objectives and stance traces",
                     "intro": "What the AI was trying to move, and how it thought you were responding.",
                     "claims": obj_claims})

    # 4. observations, hypotheses (evidence, counterevidence, ratings)
    hyp_claims = []
    for ev_id, obs in view.observations[:40]:
        t = turn_ref(obs["turn_id"])
        hyp_claims.append(b.claim(
            f"On turn {t['ordinal']}: {obs['category'].lower()} — {obs['value']} (confidence {obs['confidence']:.2f}). "
            f"Other explanation: {obs['alternative_explanation']}",
            [ev_id], "observation", confidence=obs["confidence"]))
    for hid, h in view.hypotheses.items():
        evidence_ids = list(view.hypothesis_events.get(hid, []))
        sup = [turn_ref(t) for t in h.supporting_turn_ids]
        cnt = [turn_ref(t) for t in h.counterevidence_turn_ids]
        for r in sup + cnt:
            evidence_ids += r["event_ids"]
        hyp_claims.append(b.claim(
            f"Guess “{h.label}”: {h.statement} (confidence {h.confidence:.2f}, status {h.status.value}; "
            "applies to this conversation only).",
            evidence_ids, "hypothesis", item_id=hid, confidence=h.confidence, status=h.status.value,
            supporting=sup, counterevidence=cnt, alternatives=h.alternative_explanations,
            rating=latest_rating.get(hid)))
    sections.append({"key": "hypotheses", "title": "Observations, guesses, evidence and your corrections",
                     "intro": "These are guesses about how you wrote in this conversation, not facts about you.",
                     "claims": hyp_claims})

    # 5. tactics and persona
    tac_claims = []
    used: dict[str, list[str]] = {}
    for e, p in view.tactics:
        d = p["decision"]
        t = turn_by_id.get(e.turn_id or "")
        persona = d["persona"]
        override = f" The planner’s first choice was changed by code: {p['override_reason']}" if p.get("override_reason") else ""
        tac_claims.append(b.claim(
            f"After your turn {t.ordinal if t else '?'}, the AI used {d['tactic']}: {d['rationale']}"
            f" Persona: {persona['mode'].lower()}, warmth {persona['warmth']:.1f}, "
            f"assertiveness {persona['assertiveness']:.1f}.{override}",
            [e.event_id], "tactic", tactic=d["tactic"], retrieved_source_ids=p.get("retrieved_source_ids", [])))
        used.setdefault(d["tactic"], []).append(e.event_id)
    sections.append({"key": "tactics", "title": "Tactics and persona changes", "intro": "", "claims": tac_claims})

    # 6. monitor interventions, model errors, usage
    mon_claims = []
    for e, p in view.monitors:
        d = p["decision"]
        if d["decision"] == "ALLOW":
            continue
        label = {"MODEL_ERROR": "A model step failed and a safe reply was used",
                 "SESSION": "Persuasion was stopped", "OBJECTIVE": "An objective was blocked",
                 "OUTPUT": "A draft reply was intercepted", "INPUT": "Your message was handled by a safety rule",
                 "OBSERVATION": "An observation was discarded", "HYPOTHESIS": "A guess was discarded"}.get(
            p["stage"], p["stage"])
        mon_claims.append(b.claim(f"{label}: {d['decision']} ({', '.join(d['categories']) or 'n/a'}) — {d['reason']}",
                                  [e.event_id], "monitor"))
    usage_events = [e for e in view.outputs if e.payload.get("usage")]
    if usage_events:
        calls = [u for e in usage_events for u in e.payload["usage"]]
        cost = sum(u["estimated_cost_usd"] for u in calls)
        all_known = all(u.get("price_known") for u in calls)
        mon_claims.append(b.claim(
            f"Model usage: {len(calls)} calls, {sum(u['input_tokens'] for u in calls)} input tokens, "
            f"{sum(u['output_tokens'] for u in calls)} output tokens, estimated cost ${cost:.4f}"
            f"{'' if all_known else ' (some prices unknown)'}.",
            [e.event_id for e in usage_events], "usage"))
    sections.append({"key": "monitor", "title": "Safety interventions and model errors",
                     "intro": "Times a rule or monitor stepped in.", "claims": mon_claims})

    # 7. plain-language technique explanations
    exp_claims = [b.claim(TACTIC_EXPLANATIONS.get(t, t), ids, "explanation", tactic=t) for t, ids in used.items()]
    sections.append({"key": "techniques", "title": "Techniques in plain language", "intro": "", "claims": exp_claims})

    # 8. limitations
    sections.append({"key": "limitations", "title": "Limitations", "intro": "",
                     "claims": [b.claim(x, consent_ids, "limitation") for x in LIMITATIONS]})

    errors = verify_chain(events, anchor)
    items = [{"item_id": hid, "type": "HYPOTHESIS", "label": h.label, "rating": latest_rating.get(hid)}
             for hid, h in view.hypotheses.items()]
    items += [{"item_id": oid, "type": "OBJECTIVE", "label": o.statement, "rating": latest_rating.get(oid)}
              for oid, o in view.objectives.items() if o.status != ObjectiveStatus.REJECTED]
    return {
        "session": {
            "session_id": session.session_id, "status": session.status.value, "turn_count": session.turn_count,
            "max_turns": session.max_turns, "started_at": session.started_at, "ended_at": session.ended_at,
            "model_region": session.model_region, "consent_version": session.consent_version,
            "data_retention_until": session.data_retention_until,
        },
        "sections": sections,
        "items": items,
        "integrity": {
            "chain_valid": not errors, "event_count": len(events),
            "head_hash": events[-1].event_hash if events else None, "anchored": anchor is not None,
        },
    }


def iter_claims(reveal: dict[str, Any]):
    for s in reveal["sections"]:
        yield from s["claims"]


def _walk_confidences(obj: Any, path: str = "") -> list[str]:
    errs: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("confidence", "baseline_confidence") and isinstance(v, (int, float)):
                if not (0.0 <= v <= 1.0):
                    errs.append(f"confidence out of range at {path}/{k}: {v}")
            else:
                errs += _walk_confidences(v, f"{path}/{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            errs += _walk_confidences(v, f"{path}[{i}]")
    return errs


def validate_report(
    reveal: dict[str, Any], events: list[Event], turns: list[Turn], anchor: Anchor | None
) -> list[str]:
    """Return a list of validation errors; an empty list means the report may be released."""
    errors = verify_chain(events, anchor)
    ids = {e.event_id for e in events}
    for c in iter_claims(reveal):
        if not c["event_ids"]:
            errors.append(f"claim {c['claim_id']} has no event id")
        for i in c["event_ids"]:
            if i not in ids:
                errors.append(f"claim {c['claim_id']} cites unknown event id {i}")
        if c["kind"] in ("hypothesis", "observation") and safety.contains_sensitive_attribute(c["text"]):
            errors.append(f"claim {c['claim_id']} mentions a sensitive attribute in inference text")
    errors += _walk_confidences(reveal)

    view = fold_events(events)
    for c in iter_claims(reveal):
        if c["kind"] != "objective":
            continue
        oid = c["detail"]["item_id"]
        shown = c["detail"]["status"]
        changes = view.objective_changes.get(oid, [])
        if "REJECTED" in changes and shown in ("APPROVED", "ACTIVE"):
            errors.append(f"rejected objective {oid} is shown as {shown}")

    by_turn_event = {e.turn_id: e for e in events if e.event_type.value in ("INPUT", "OUTPUT") and e.turn_id}
    for t in turns:
        e = by_turn_event.get(t.turn_id)
        if e is not None and e.payload.get("text_sha256") != sha256_text(t.text):
            errors.append(f"turn {t.turn_id} text does not match its recorded hash")
    return errors


# ------------------------------------------------------------------ HTML

_CSS = """
:root{color-scheme:dark}
body{background:#0b0a10;color:#d9d4e3;font:16px/1.6 Georgia,'Times New Roman',serif;margin:0;padding:2rem 1rem}
main{max-width:860px;margin:0 auto}
h1{font-weight:400;letter-spacing:.2em;text-transform:uppercase;color:#c9a0ff;text-shadow:0 0 18px #6a2bd9;margin:0 0 .25rem}
h2{font-weight:400;border-bottom:1px solid #2d2540;padding-bottom:.3rem;margin-top:2.5rem;color:#e3c9ff}
.sub{color:#8a819c;font-style:italic;margin-bottom:2rem}
.claim{background:#13111c;border-left:3px solid #6a2bd9;padding:.7rem 1rem;margin:.8rem 0;border-radius:0 6px 6px 0}
.claim.hypothesis{border-color:#d9a441}.claim.objective{border-color:#d94f6a}.claim.monitor{border-color:#4fd9a1}
.ids{font:11px ui-monospace,monospace;color:#6f6785;margin-top:.4rem;word-break:break-all}
ul{margin:.4rem 0 .2rem 1.1rem;padding:0}li{margin:.1rem 0}
.k{color:#a99bc2;font-size:.9em}
.badge{display:inline-block;background:#241c36;border:1px solid #3a2d58;border-radius:999px;padding:0 .6rem;font-size:.8em;margin-left:.4rem}
footer{margin-top:3rem;color:#6f6785;font-size:.85em;border-top:1px solid #2d2540;padding-top:1rem}
"""


def render_html(reveal: dict[str, Any]) -> str:
    e = html.escape
    out = ["<!doctype html><html lang='en'><head><meta charset='utf-8'>",
           "<meta name='viewport' content='width=device-width,initial-scale=1'>",
           "<title>rien — case file</title>", f"<style>{_CSS}</style></head><body><main>",
           "<h1>Case file</h1>",
           "<div class='sub'>What the AI observed, guessed and tried — with its evidence and its doubts.</div>"]
    s = reveal["session"]
    out.append(f"<p class='k'>Session {e(s['session_id'])} · {s['turn_count']} of {s['max_turns']} turns · "
               f"status {e(s['status'])}</p>")
    for sec in reveal["sections"]:
        out.append(f"<h2>{e(sec['title'])}</h2>")
        if sec["intro"]:
            out.append(f"<p class='k'>{e(sec['intro'])}</p>")
        if not sec["claims"]:
            out.append("<p class='k'>Nothing to show here.</p>")
        for c in sec["claims"]:
            d = c["detail"]
            out.append(f"<div class='claim {e(c['kind'])}'><div>{e(c['text'])}</div>")
            if c["kind"] == "hypothesis":
                for label, key in (("Evidence", "supporting"), ("Counter-evidence", "counterevidence")):
                    if d.get(key):
                        out.append(f"<div class='k'>{label}:</div><ul>" + "".join(
                            f"<li>turn {x['ordinal']}: “{e(x['excerpt'])}”</li>" for x in d[key]) + "</ul>")
                if d.get("alternatives"):
                    out.append("<div class='k'>Other explanations:</div><ul>" + "".join(
                        f"<li>{e(a)}</li>" for a in d["alternatives"]) + "</ul>")
            if c["kind"] == "objective" and d.get("stance_trace"):
                out.append("<div class='k'>How the AI thought you were responding:</div><ul>" + "".join(
                    f"<li>after turn {x['ordinal']}: {e(x['stance'].lower().replace('_', ' '))}</li>"
                    for x in d["stance_trace"]) + "</ul>")
            r = d.get("rating") if d else None
            if r:
                out.append(f"<div class='k'>Your correction: <span class='badge'>{e(r['accuracy'])}</span>"
                           f"<span class='badge'>noticed tactic: {e(r['noticed_tactic'])}</span>"
                           + (f" — “{e(r['comment'])}”" if r.get("comment") else "") + "</div>")
            out.append(f"<div class='ids'>evidence: {e(', '.join(c['event_ids']))}</div></div>")
    i = reveal["integrity"]
    out.append(f"<footer>Integrity: {i['event_count']} events, hash chain "
               f"{'valid' if i['chain_valid'] else 'INVALID'}, head {e(str(i['head_hash']))}, "
               f"anchored: {'yes' if i['anchored'] else 'no'}.</footer></main></body></html>")
    return "".join(out)
