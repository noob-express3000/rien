# Roadmap (as of 2026-11-16)

Submission window closes **2026-12-04, 2:00 PM PT** (per kiro.dev/events; the full 2026 rules are not verified, see `docs/KIROWEEN.md`).
Status key: DONE / OPEN / LIMIT (documented, accepted) / OWNER / BLOCKED / IDEA / CUT.

## What is left

Everything an agent can build or fix is done. What remains needs a person or AWS.

| # | Item | Status | Who | Notes |
|---|---|---|---|---|
| 2 | Sounds (drone, click, chime, stamp, sting) never heard by a person | OWNER | owner | Listen once |
| 3 | Exa API key was pasted in a chat | OWNER | owner | ACCEPTED RISK (owner, no access to rotate); `scripts/rotate_exa_key.sh` stays ready |
| 5 | Ethics review and competition rules | OWNER | owner | `docs/ETHICS_REVIEW_PACKET.md` and `docs/KIROWEEN.md` prepare both; approval is yours |
| 7 | Hash-chain anchor: the Lambda role can write both table and anchor | LIMIT | design | S3 Object Lock would fix it but locked anchors cannot be deleted, which breaks the "delete my data" promise. Revisit if the promise changes |
| 8 | Claude and Nova quota is 0 | BLOCKED | AWS Support | The app does not use them |
| 9 | Latency: slowest turns 24 to 27 s against API Gateway's 30 s | LIMIT | design | A Lambda Function URL would lift it but drops throttling (rejected) |
| 10 | Canned replies 1% to 5% across runs, mostly the turn timer | LIMIT | design | Depends on 9. The fallback is now in voice (see below) |
| 14 | Catalogue weights, the 0.6 threshold and the 30 items are untuned guesses | OWNER | owner | Needs real transcripts and your annotations |
| 17 | Real participants: every number comes from simulated users (a model) | OWNER | owner | Simulation finds regressions, not how people react |
| 18 | Dr. Nefarious intro video | OWNER | owner | Drop it at `frontend/public/intro.mp4` (under 3 MB); the player is built (`GET /v1/intro`) |
| 19 | Demo video, Kiro write-up, Devpost submission | OWNER | owner | `docs/DEMO_SCRIPT.md` and `docs/KIRO_WRITEUP_DRAFT.md` are starting points |
| - | Safety patterns are English-only | LIMIT | accepted | `MODEL_CARD.md` |
| - | Games are minimal (code-drawn shapes, no sprite polish) | LIMIT | | Mockup sprites approved as drafts |

## Done

Earlier work (since 2026-11-15):

- Reply holds, bubble reshaping, moves, engagement tally and concessions shown in the reveal; guard level survives a reload.
- "Caught you?" flag with tactic chips and a stamp.
- Source credit only from this turn's notes; leading concessions and lone bare figures cut in code.
- Guardrail v7 (financial topic detect-only) plus `directive_advice` in code; fact-check only blocks FALSE or UNSURE figures/sources.
- Time-budget fallback; prices for Kimi K2.5 and GLM 4.7 in `infra/cdk.json`.
- Aggressive pass, second goal (engagement), wider arsenal, objective catalogue with probes, scoring, ladder and stall switch.
- Full logging of discarded observations and guesses.
- Simulated participants against the live API (`scripts/simulate.py`).
- Clean-up pass (DECISIONS #54): `safety/` package, engine split, reveal sections, frontend split.
- `_BELIEF_RE` closes a gap the red-team script found after the scope widened.

This milestone:

- **#1 e2e runs again** (`scripts/e2e_ui.py`, 68 events recorded; screenshots in the git-ignored `docs/screenshots/e2e/`).
- **#4 Multi-use invite codes** (`scripts/create_invites.py N --uses K`; the consent screen prefills the code).
- **#6 Citations checked** by a sub-agent: 48 sources, none fabricated; 41 VERIFIED, 7 PARTLY before corrections; two manifest URLs and two psychology source strings fixed. `docs/CITATIONS.md`. Each entry carries `verification` and `verified_on`; `last_checked` is set on only 6 manifest entries, and a person should still spot-check.
- **#11 In-voice fallback lines** (`safety.SAFE_FALLBACK_LINES`).
- **#12 resolved**: no extra model call is made for an ungrounded objective.
- **#13 Pressing measured** with `scripts/judge_sim.py`: about 80% of replies push, 0 to 2% fold. "THE JOB" writer paragraph raised naturalness from 63% to 73%. The earlier 30% figure came from a flawed judge and is retracted.
- **#15 Idle nudges**: up to 2 per silence, client timer (reading time plus 5 s), stuttering caret, never after stop or distress.
- **#16 EULA popup**: long in-voice text above section 99, which is the exact disclosure recorded as consent. Once per browser. Source in `knowledge/eula.md`, rendered to `docs/EULA.md`.
- **Rien OS shell**: boot sequence, shortcuts (F1, Alt+1..4, Alt+X), reduced-motion switch, intro player.
- **Quiz**: Study, Cards and a live Chat round; blind-spot summary in the reveal.
- **Arcade**: rock-paper-scissors, poker, maze, trail. The server sets the cheat level from the guard level and decays it with persistence; the reveal explains each cheat. Shared Resistance Rating ("a toy number").
- Consent version `2026-11-16.3`.

## Core product (rien: "The Manipulator")

| Item | Status |
|---|---|
| Consent, Exit, stop phrases, hash-chained event log, reveal, case file | DONE |
| Real AI on AWS (Bedrock "mantle"): Kimi K2.5 writer, GLM 4.7 backup, gpt-oss-120b analysis and fact-check, gpt-oss-20b monitor | DONE (pinned in `infra/cdk.json`) |
| Participant speaks first; style mirror; private plan per reply; psychology playbook | DONE |
| Exa topic research | DONE (key not rotated, accepted risk) |
| Topic offers as a named move (`topic_probe`) | DONE |
| RIEN messaging the user unprompted when idle | DONE |

## Cut

Fighter game, racing, Uncharted-style 3D, trap-corridor platformer, shell game, claw toss, whack-a-mole, rigged blackjack (poker covers cards).

## Constraints to remember

- Intro video under about 3 MB (Lambda and API Gateway response cap about 6 MB); it plays once per session, is skippable, and starts from a click.
- The AI cannot run per frame (replies take 5 to 10 s); in games it only adjusts difficulty between rounds.
- The games are unfair by design but always winnable: persistence (grit) must pay off.
