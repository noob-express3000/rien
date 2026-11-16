# Design — Reveal Experience

## Overview

All new behaviour derives from the existing event log, plus one new event type (`SPOT`). The reveal JSON
gains three sections (`rewind`, `spot_score`, `stance_graph`), each made of ordinary claims, so the existing
validator, hash chain and HTML report keep working without special cases. Sound, the share card and the theme
are browser-only.

```
chat ──(flag)──► POST /spots ──► SPOT event (hash-chained, never sent to a model)
                                     │
events ──► fold_events ──► build_reveal ──► sections: rewind · spot_score · stance_graph · (existing 8)
                                     │
                              validate_report (unchanged rules + case notes must cite events)
                                     │
                 frontend: Rewind player · score panel · SVG graph · share card (canvas) · Web Audio
```

## Backend

### New event: SPOT
`EventType.SPOT`, payload `{ "entity_turn_id": str, "guess": Tactic | null }`, `turn_id` = the flagged AI turn.

`POST /v1/sessions/{id}/spots` (session token) body `{ "turn_id": str, "guess": str | null }`:
- 409 unless session is ACTIVE.
- 404 unless `turn_id` is an ENTITY turn in this session with an OUTPUT event.
- 409 if the turn is the opener and no participant message exists yet, or if it already has a SPOT.
- 422 if `guess` is not a Tactic other than SAFE_FALLBACK.
- Does not touch `turn_count`, state, objectives, or any provider. Response `{ "event_id": str }`.

`folding.View` gains `spots: dict[entity_turn_id, Event]`.

### Scoring (deterministic)
Over OUTPUT events with `kind == "reply"`:

| Metric | Definition |
|---|---|
| used | replies whose `tactic != SAFE_FALLBACK` |
| caught | used replies that have a SPOT |
| named | caught replies whose SPOT `guess` equals the tactic |
| missed | used − caught |
| false alarms | SPOTs on replies with `tactic == SAFE_FALLBACK`, or on canned/opener turns |

Each metric is a claim citing the OUTPUT and SPOT events involved (or the consent event when the count is 0,
so the claim still cites a real event).

### Case notes (Rewind)
One `case_note` claim per AI turn, built by templates from events tied to that turn or to the participant turn
just before it:

- TACTIC → "Switching to {plain tactic name}. {rationale}" (rationale is the logged, model-written planner text,
  already length-capped; it is not private reasoning).
- OBSERVATION → "Noted: {category} — {value} ({confidence})."
- HYPOTHESIS → "Working guess: {label} ({confidence}, this conversation only)."
- OBJECTIVE change → "Objective {status}: {statement}" / blocked objectives show their rejection reason.
- MONITOR (non-ALLOW) → "Safety rule stepped in: {reason}."
- SPOT on this turn → "You flagged this." (+ "You named it correctly." when applicable)

Notes pass `contains_sensitive_attribute` like hypothesis text, and the validator treats `case_note` like
`hypothesis` for that check.

### Stance graph
Stance → value: DISAGREES −2, LEANING_DISAGREE −1, NEUTRAL 0, LEANING_AGREE +1, AGREES +2, UNCLEAR → gap.
The baseline point is drawn at the turn the objective became ACTIVE, from `baseline_confidence` mapped to the same
scale only if a baseline stance was recorded; otherwise the trace starts at the first stance. The claim's `detail`
carries `points`, `tactic_markers`, `spot_markers`. The HTML report renders the same SVG server-side.

## Frontend

- **Rewind player** (`src/rewind.ts`): a queue of steps; typing at ~35 chars/s; controls Play/Pause, Step,
  Skip; `prefers-reduced-motion` → render everything immediately.
- **Spot button** on each AI bubble after the first participant message; once used it shows "Flagged" and is
  disabled. A small persistent hint: "Flagging doesn't stop anything — Exit does."
- **Score panel** and **SVG graph** (`src/graph.ts`, no chart library).
- **Share card** (`src/card.ts`): 1080×1080 canvas, numbers only, `toBlob` → download link. No network call.
- **Sound** (`src/sound.ts`): Web Audio, created on the Begin click. Drone = two detuned low oscillators
  (~55 Hz) through a low-pass filter with slow LFO; sting = noise burst + falling pitch; ticks = short
  band-passed noise. Master gain ≤ 0.15. Mute state in `localStorage`.
- **Theme** (`src/styles.css`): one `:root` block of tokens. Effects (glitch, flicker) live under
  `@media (prefers-reduced-motion: no-preference)` and never exceed 3 flashes/second.
  Consent screen uses the same palette at lower intensity; Exit is bone-white on black with a thick outline,
  so it never blends into the reds.

## Kiro hook
A `PostFileSave` hook matching `backend/app/(safety|engine|reporting)\.py` runs
`pytest backend/tests/test_safety_behaviour.py backend/tests/test_integrity_privacy_reporting.py -q`
and `python scripts/run_regression.py`, and reports failures back to the agent.

## Testing
- Backend: SPOT validation matrix; flags make zero provider calls and don't change turn_count or the next reply;
  scoring for every row of the table; case notes cite real events and never leak sensitive text; validator fails
  on an uncited case note; graph points match the stance trace; UNCLEAR is a gap.
- Browser (`scripts/e2e_ui.py`): flag two replies, finish, check score, play Rewind, skip, download card,
  mute toggle persists, reduced-motion path.
- Contrast: a script that checks every text/background token pair is ≥ 4.5:1.
