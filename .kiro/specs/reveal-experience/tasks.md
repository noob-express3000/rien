# Tasks — Reveal Experience

Order matters: backend contracts first, then UI, then polish. Each task ends with its tests passing.

- [ ] 1. Palette decision (blocked on the user picking an option from `docs/palette-preview.png`)
- [ ] 2. SPOT event
  - [ ] 2.1 `EventType.SPOT`, `View.spots`, `POST /v1/sessions/{id}/spots` with the validation matrix (Req 2.2–2.5)
  - [ ] 2.2 Tests: validation, zero provider calls, turn_count and AI behaviour unchanged, hash chain valid
- [ ] 3. Scoring section `spot_score` with event-cited claims (Req 2.6–2.7) + tests for every metric
- [ ] 4. Case notes section `rewind` (Req 1.3–1.4) + validator rule + sensitive-text tests
- [ ] 5. Stance graph section `stance_graph` + server-side SVG in the HTML case file (Req 3) + tests
- [ ] 6. Theme: tokens, contrast check script, reduced-motion and flash limits (Req 6)
- [ ] 7. Spot button and hint in chat (Req 2.1, 2.4)
- [ ] 8. Rewind player with controls and reduced-motion path (Req 1.1–1.2, 1.5–1.6)
- [ ] 9. Score panel + SVG graph with text alternative (Req 2.6, 3.4)
- [ ] 10. Share card download, numbers only (Req 4)
- [ ] 11. Sound: drone, sting, ticks, persistent mute (Req 5)
- [ ] 12. Kiro safety guard hook (Req 7)
- [ ] 13. Extend `scripts/e2e_ui.py`; rerun all tests, red-team, browser run; refresh screenshots
- [ ] 14. Redeploy to AWS and repeat the live browser pass
