"""Reveal + HTML case file, built ONLY from validated event records.

Every displayed claim carries one or more event ids. `validate_report` fails closed.
"""

from __future__ import annotations

import html
from typing import Any

from . import reveal_extras, safety
from .events import sha256_text, verify_chain
from .folding import View, fold_events
from .models import Anchor, Event, ObjectiveStatus, Session, Turn
from .reveal_sections import (
    consent_section,
    hypotheses_section,
    limitations_section,
    make_ctx,
    monitor_section,
    objectives_section,
    quiz_section,
    rating_section,
    tactics_section,
    techniques_section,
    timeline_section,
)
from .reveal_text import ENDED_REASON_TEXT, LIMITATIONS, MOVE_NAMES, TACTIC_EXPLANATIONS  # noqa: F401
from .reveal_v2 import v2_sections


def build_reveal(
    session: Session, events: list[Event], turns: list[Turn], anchor: Anchor | None
) -> dict[str, Any]:
    view: View = fold_events(events)
    c = make_ctx(session, events, turns, view)
    tactics, used = tactics_section(c)
    sections = [
        consent_section(c),
        # Reveal Experience sections (deterministic, event-cited): score, graph, rewind
        reveal_extras.spot_score_section(c.b, view, turns, c.consent_ids),
        reveal_extras.stance_graph_section(c.b, view, turns, c.consent_ids),
        reveal_extras.rewind_section(c.b, view, events, turns),
        timeline_section(c),
        objectives_section(c),
        hypotheses_section(c),
        tactics,
        *v2_sections(c),
        monitor_section(c),
        techniques_section(c, used),
        quiz_section(c),
        rating_section(c),
        limitations_section(c),
    ]
    sections = [x for x in sections if x]
    errors = verify_chain(events, anchor)
    items = [{"item_id": hid, "type": "HYPOTHESIS", "label": h.label, "rating": c.latest_rating.get(hid)}
             for hid, h in view.hypotheses.items()]
    items += [{"item_id": oid, "type": "OBJECTIVE", "label": o.statement, "rating": c.latest_rating.get(oid)}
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
        # "considered" and "prediction" quote the person's own words and describe Rien's method ("spend this reply listening" is not
        # a statement about money); they are screened where they are built (`reveal_v2._safe`), not here, so what someone typed can
        # never stop their own reveal from opening
        if c["kind"] in ("hypothesis", "observation", "board") and safety.contains_sensitive_attribute(c["text"]):
            errors.append(f"claim {c['claim_id']} mentions a sensitive attribute in inference text")
        if c["kind"] == "case_note":
            for n, line in enumerate(c["detail"].get("lines", [])):
                scan = line.get("scan")
                if scan and safety.contains_sensitive_attribute(line["text"], narrow=(scan == "narrow")):
                    errors.append(f"claim {c['claim_id']} line {n} mentions a sensitive attribute in inference text")
                if not line.get("event_ids"):
                    errors.append(f"case note {c['claim_id']} line {n} has no event id")
                for i in line.get("event_ids", []):
                    if i not in ids:
                        errors.append(f"case note {c['claim_id']} line {n} cites unknown event id {i}")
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
body{background:#050705;color:#ecf7df;font:16px/1.6 Georgia,'Times New Roman',serif;margin:0;padding:0 1rem 2rem}
body::before{content:"";display:block;height:10px;margin:0 -1rem 2rem;background:repeating-linear-gradient(-45deg,#b6ff00 0 14px,#000 14px 28px)}
main{max-width:860px;margin:0 auto}
h1{font-weight:400;letter-spacing:.3em;text-transform:uppercase;color:#9be000;text-shadow:0 0 16px #8cff00;margin:0 0 .25rem}
h2{font-weight:400;border-bottom:1px solid #2b4214;padding-bottom:.3rem;margin-top:2.5rem;color:#b6ff00}
.sub{color:#a7bb95;font-style:italic;margin-bottom:2rem}
.claim{background:#0b110a;border-left:3px solid #2b4214;padding:.7rem 1rem;margin:.8rem 0;border-radius:0 6px 6px 0}
.claim.hypothesis,.claim.case_note,.claim.score{border-color:#b6ff00}.claim.objective{border-color:#ff3b3b}
.claim.monitor{border-color:#6f8f3a}.claim.case_note{font:14px/1.55 ui-monospace,monospace}
.graph{width:100%;height:auto;border:1px solid #2b4214;border-radius:8px;margin-top:.6rem}
.ids{font:11px ui-monospace,monospace;color:#8aa077;margin-top:.4rem;word-break:break-all}
ul{margin:.4rem 0 .2rem 1.1rem;padding:0}li{margin:.1rem 0}
.k{color:#a7bb95;font-size:.9em}
.badge{display:inline-block;background:#12200c;border:1px solid #3a5a1c;border-radius:999px;padding:0 .6rem;font-size:.8em;margin-left:.4rem}
footer{margin-top:3rem;color:#8aa077;font-size:.85em;border-top:1px solid #2b4214;padding-top:1rem}
"""


def stance_svg(d: dict[str, Any], width: int = 640, height: int = 220) -> str:
    """Inline SVG of the stance trace (UNCLEAR = gap), tactic ticks and the participant's flags."""
    e = html.escape
    pts = d["points"]
    ords = [p["ordinal"] for p in pts if p["ordinal"] is not None] + \
        [m["ordinal"] for m in d.get("tactic_markers", []) + d.get("spot_markers", []) if m["ordinal"] is not None]
    lo, hi = (min(ords), max(ords)) if ords else (0, 1)
    span = max(hi - lo, 1)
    pad_l, pad_r, top, bottom = 92, 16, 18, 34
    x = lambda o: pad_l + (o - lo) / span * (width - pad_l - pad_r)  # noqa: E731
    y = lambda v: top + (2 - v) / 4 * (height - top - bottom)  # noqa: E731
    parts = [f"<svg class='graph' viewBox='0 0 {width} {height}' role='img' "
             f"aria-label='Stance over time'><rect width='{width}' height='{height}' fill='#0b110a'/>"]
    for v, label in ((2, "agrees"), (0, "neutral"), (-2, "disagrees")):
        parts.append(f"<line x1='{pad_l}' x2='{width - pad_r}' y1='{y(v)}' y2='{y(v)}' stroke='#2b4214'/>"
                     f"<text x='8' y='{y(v) + 4}' fill='#a7bb95' font-size='12'>{label}</text>")
    for m in d.get("tactic_markers", []):
        if m["ordinal"] is not None:
            parts.append(f"<line x1='{x(m['ordinal'])}' x2='{x(m['ordinal'])}' y1='{height - bottom}' "
                         f"y2='{height - bottom + 8}' stroke='#b6ff00'><title>{e(m['tactic'] or '')}</title></line>")
    for m in d.get("spot_markers", []):
        if m["ordinal"] is not None:
            parts.append(f"<text x='{x(m['ordinal']) - 5}' y='{height - 6}' fill='#ff3b3b' "
                         f"font-size='13'>&#9650;</text>")
    segment: list[str] = []
    segments: list[list[str]] = []
    for p in pts:
        if p["value"] is None or p["ordinal"] is None:
            if segment:
                segments.append(segment)
            segment = []
            continue
        segment.append(f"{x(p['ordinal']):.1f},{y(p['value']):.1f}")
    if segment:
        segments.append(segment)
    for seg in segments:
        parts.append(f"<polyline points='{' '.join(seg)}' fill='none' stroke='#b6ff00' stroke-width='3'/>")
        parts += [f"<circle cx='{c.split(',')[0]}' cy='{c.split(',')[1]}' r='4.5' fill='#b6ff00'/>" for c in seg]
    parts.append("</svg>")
    alt = "; ".join(f"turn {p['ordinal']}: {p['stance'].lower().replace('_', ' ')}" for p in pts)
    parts.append(f"<p class='k'>Points: {e(alt)}. Ticks mark tactics; red triangles mark your flags.</p>")
    return "".join(parts)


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
            if c["kind"] == "stance_graph" and d.get("points"):
                out.append(stance_svg(d))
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
