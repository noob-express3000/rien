# Tasks — Reveal Experience

Order matters: backend contracts first, then UI, then polish. Each task ends with its tests passing.

- [x] 1. Palette decision → **C · Biohazard** (user choice)
- [x] 2. SPOT event
  - [x] 2.1 `EventType.SPOT`, `View.spots`, `POST /v1/sessions/{id}/spots` with the validation matrix (Req 2.2–2.5)
  - [x] 2.2 Tests: validation, zero provider calls, turn_count and AI behaviour unchanged, hash chain valid
- [x] 3. Scoring section `spot_score` with event-cited claims (Req 2.6–2.7) + tests for every metric
- [x] 4. Case notes section `rewind` (Req 1.3–1.4) + validator rule + sensitive-text tests
- [x] 5. Stance graph section `stance_graph` + server-side SVG in the HTML case file (Req 3) + tests
- [x] 6. Theme: tokens, contrast test against the shipped CSS, reduced-motion and flash limits (Req 6)
- [x] 7. Spot button and hint in chat (Req 2.1, 2.4)
- [x] 8. Rewind player with controls and reduced-motion path (Req 1.1–1.2, 1.5–1.6)
- [x] 9. Score panel + SVG graph with text alternative (Req 2.6, 3.4)
- [x] 10. Share card download, numbers only (Req 4)
- [x] 11. Sound: drone, sting, ticks, persistent mute (Req 5)
- [x] 12. Kiro safety guard hook (Req 7) — verified it blocks a weakened rule
- [x] 13. Extend `scripts/e2e_ui.py`; rerun all tests, red-team, browser run; refresh screenshots
- [ ] 14. Redeploy to AWS and repeat the live browser pass

## Changes made during implementation
- **The opener can never be flagged** (design said "before any participant message"). It's a fixed greeting,
  not a tactic, so flagging it could only ever be a false alarm.
- **Turn numbers match the chat counter everywhere** (your nth message and its reply are turn n; opener = 0).
  Transcript ordinals were showing as "TURN 3" for the first reply. Found in the screenshots, not by a test;
  a test now pins it.
- **Pre-objective rationale reworded** to "No target yet: warming you up and learning how you talk."
  The old "conversing neutrally" contradicted the tactic being counted.
- **`[hidden]` CSS fix**: component `display` rules overrode the `hidden` attribute (Rewind controls stayed
  visible under reduced motion). Caught by the browser test.
- **Sound is not automatically tested** beyond "no errors": headless Chromium has no audio output. It needs one
  listen-through in a real browser.
