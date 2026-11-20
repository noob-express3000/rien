# Roadmap (as of 2026-11-19)

Kiroween submission closes **2026-12-04, 2:00 PM PT** (Dec 5, 00:00 GMT+2). Status key: OWNER / LIMIT (documented,
accepted) / BLOCKED / IDEA.

## What is left

The build is functionally complete; this phase was clean-up. What remains needs a person, AWS, or a decision.

| Item | Status | Notes |
|---|---|---|
| Phone test by the owner of the new flow, reveal pages and Study | OWNER | `scripts/live_ui_check.py` does an automated pass; feel and pacing need a person |
| Real sounds | OWNER | Generate with ElevenLabs from `docs/SOUND_BRIEF.md` (credits reset on the 26th); the synth stand-ins play until then |
| Real participants (every number so far comes from simulated users) | OWNER | Also needed to tune catalogue weights and the 0.6 threshold |
| Make the repo public, demo video, Kiro write-up, Devpost submission | OWNER | `docs/KIROWEEN.md`, `docs/DEMO_SCRIPT.md`, `docs/KIRO_WRITEUP_DRAFT.md` |
| Desktop layout tuning | IDEA | Same layout as phones, inside the CRT bezel; works, not tuned |
| Dr. Nefarious intro video | OWNER | Optional; brief in `docs/mockups/dr-nefarious-intro.md`; drop it at `frontend/public/intro.mp4` (under 3 MB) |
| Alarm emails | OWNER | Redeploy with `-c budget_email=you@example.com` (`docs/RUNBOOK.md`) |
| Exa key pasted in a chat once | LIMIT | Accepted risk (owner); not in the repo |
| Hash-chain anchor writable by the same role | LIMIT | Object Lock would break "delete my data" |
| Slowest turns 24 to 27 s against the 30 s API limit; canned replies 1% to 5% | LIMIT | Falls back in voice |
| Lambda concurrency limit 10 (account) | LIMIT | More than about 10 people chatting at once will see throttling |
| Claude and Nova quota 0 | BLOCKED | Not used |
| Safety patterns English only | LIMIT | `MODEL_CARD.md` |

## Done (this phase, newest first)

- Final batch (2026-11-19): arcade removed; one path, Chat then The reveal then Study, with locks and end-chat prompts; five
  colours and a CRT menu; immersive agreement (no borders, controls appear at the end); flag popover; the reveal one section
  per screen; a drawn stance graph; faster Exit (one event read, 1024 MB Lambda) and instant navigation; Study with a
  library of 26 topics and a tutor; sound brief for ElevenLabs.

- Two phosphors: green is you, amber is Rien, red is danger, on neutral graphite; themes ice and white; the menu rebuilt on one
  grid (one left edge, one row height, settings pinned at the bottom).

- The menu is the only navigation (no back buttons, no arcade home, one flat ARCADE list); symbols for plain actions;
  modern rounded look.

- The hunted maze: bigger mazes with loops and rooms, one door, fair announced wall shifts, hunters that perceive only what they
  can see or hear (fairness and win rates tested); the campaign removed, the maze unlocks the themes (spec `.kiro/specs/hunted-maze/`).

- Arcade expansion: 13 games, The Seven Rooms campaign (removed 2026-11-18) and colour themes (spec
  `.kiro/specs/arcade-expansion/`).

- Second pass on the owner's phone test: Exit only in the chat (it ended the chat from the games), chat quiz without a chat, no case
  names, borderless windows, Trail cut, full-screen maze with three levels, shards, footprints, ping and map.

- Clean-up: one checkbox agreement and no Ready screen; quieter chat; duplicate CSS rules merged (one was breaking the flat
  maze's arrow pad); dead code and stale docs removed; live UI check script.
- Arcade without the agreement (games-only session, real game model, refused by every chat path).
- Game model (`game_model_id`, gpt-oss-20b) plays live, asked ahead; code keeps moves legal; capped at 200 calls per session.
- Minimal frame: top bar plus a drawer with collapsible groups; case names; New chat erases the old chat.
- 3D maze and trail (spec `.kiro/specs/3d-arcade/`), maze rules property-tested (fast-check).
- Reliability: live smoke test, CloudWatch alarms, GET retries, page safety net, runbook.
- Property tests for the safety filters and the event chain (Hypothesis); `safety-reviewer` custom agent; Playwright MCP config.
- Open access (invites optional), dark-voice consent text, stale-page caching fix.

Earlier milestones are in `DECISIONS.md` and the git history.

## Constraints to remember

- The tutor and the library teach; they never feed the chat's persuasion engine.
- At most five interface colours; nothing flashes more than 3 times a second.
- Consent and the disclosure must match behaviour (`.kiro/steering/safety.md` rule 12). The chat keeps its consent.
