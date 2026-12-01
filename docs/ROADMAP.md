# Roadmap (as of 2026-11-24)

Kiroween submission closes **2026-12-04, 2:00 PM PT** (Dec 5, 00:00 GMT+2). Status key: OWNER / LIMIT (documented,
accepted) / BLOCKED / IDEA.

## What is left

The build is functionally complete; this phase was clean-up. What remains needs a person, AWS, or a decision.

| Item | Status | Notes |
|---|---|---|
| Phone test by the owner of the new flow, reveal pages, background turns and Study | OWNER | `scripts/live_ui_check.py` does an automated pass; feel and pacing need a person |
| Real sounds | OWNER | Generate with ElevenLabs from `docs/SOUND_BRIEF.md` (credits reset on the 26th); the synth stand-ins play until then |
| Real participants (every number so far comes from simulated users) | OWNER | Also needed to tune catalogue weights and the 0.6 threshold |
| Make the repo public, demo video, Kiro write-up, Devpost submission | OWNER | `docs/KIROWEEN.md`, `docs/DEMO_SCRIPT.md`, `docs/KIRO_WRITEUP_DRAFT_FULL.md` |
| Desktop layout tuning | IDEA | Bubbles now fit their text; otherwise the phone layout inside the CRT bezel |
| Dr. Nefarious intro video | OWNER | Optional; brief in `docs/mockups/dr-nefarious-intro.md`; drop it at `frontend/public/intro.mp4` (under 3 MB) |
| Alarm emails | OWNER | Redeploy with `-c budget_email=you@example.com` (`docs/RUNBOOK.md`) |
| Exa key pasted in a chat once | LIMIT | Accepted risk (owner); not in the repo |
| Invite codes shown in a chat once | LIMIT | Accepted risk (owner, 2026-11-21); any code can be switched off with `scripts/create_invites.py --revoke` |
| Lambda concurrency limit 10 kept | LIMIT | Owner choice, 2026-11-21 |
| Remove the arcade leftovers (`ARCADE`, `GAME`, `GAME_MOVE`) | DONE (2026-11-24) | Confirmed by a live DynamoDB scan first: 0 ARCADE sessions among 679 stored sessions, 0 GAME/GAME_MOVE among 1,243 stored events. Enum members and the status/event-type checks referencing them removed from `models.py`, `folding.py`, `engine_quiz.py`, `api.ts` |
| v1 engine and tactic planner | DONE (2026-11-24) | Removed entirely (owner: "v1 goes... v2 stays"): `ENGINE=v1\|v2`, `USE_PLANNER`, `Engine._pipeline`, `plan_tactic`. v2 is the only engine now |
| Questions used as a crutch (reverting to a question instead of making a point) | DONE (2026-11-24) | Owner: "If thats the case we just take them away... this guy doesnt do anything else." Capping was already tried (2026-11-22, "max power") and rejected as insufficient. Now banned outright: no reply may end on a question (`style.question_limited`, `check_style`), the writer prompt and `read-plan.md`/`extractor.md` say so, `engage.question_back` removed from the move catalogue, and the planner's stalling gate (`planner._stalling`) applies from turn one, goal or no goal, not just after three deliveries |
| Hash-chain anchor writable by the same role | LIMIT | Object Lock would break "delete my data" |
| Slowest turns 24 to 27 s against the 30 s API limit; canned replies 1% to 5% | LIMIT | Falls back in voice |
| Lambda concurrency limit 10 (account) | LIMIT | More than about 10 people chatting at once will see throttling |
| Claude and Nova quota 0 | BLOCKED | Not used |
| Safety patterns English only | LIMIT | Enforced: other languages get a fixed reply and are not persuaded |
| Analyse: support resources, screenshots | IDEA | Owner: "not for now"; `docs/RISKS_AND_SAFEGUARDS.md` notes the gap |
| Full site test pass, desktop and mobile | OWNER | Weekend sprint; everything since the sound/video wiring (PRs #62, #63) has only been checked programmatically, never watched or heard in a real browser |
| Archaic-parts sweep: stale docs, dead code, copy/comment drift | OWNER | Weekend sprint, same pass. Check docs against current code (numbers, model names, file names — the kind of thing #49/#50 caught before), orphaned functions with no remaining caller outside their own test, and comments/copy that describe behaviour the code no longer matches (the Exit "door closes" CSS-comment-vs-`fx-exit` mismatch found in the sound-wiring review is the template for this) |

## Rien engine v2: live (2026-11-20)

Spec: `.kiro/specs/rien-engine-v2/`. Built and deployed: background turns, a case board, 154 moves at launch (the library has since
grown to 174, `knowledge/moves.json`), thinking ahead with a simulated person, two drafts, a code referee, learning across real
chats (anonymous counts), consent 2026-11-20.1, three new reveal sections, and the evaluation harness (`scripts/eval/`). Still open:
a concurrency load test; the reveal sections are plain lists until the UI pass; the priors file is simulation-only until real
sessions accumulate (10 per situation); the weights have never met a real person.

## Study, last (owner: "UI problem, do it last")

Owner, 2026-11-20: "Study page needs work... Too much going on... Doesnt look professional at all. All of it." From the owner's
screenshots:
- Too many parts on one page: three tabs, evidence labels on every row, folded sources, a floating "Ask RIEN" button.
- Small, faint text; no clear type hierarchy; capitalised micro-labels.
- Cards tab: a row of tiny dots, a faint prompt, four tiles with no clear order.
- The tutor pane covers the library on desktop; its starter questions are stacked chips; the input box shows a scrollbar and its
  placeholder is cut off.
- Proposed direction (to mock up first): one calm page of lessons (what it is, what it looks like, how to push back, a small
  evidence label, one practice question), the tutor at the foot of each lesson, "your chat as the case study" linking reveal turns
  to lessons, short comebacks, a one-page cheat sheet. No new topics.

Owner, 2026-11-26 (supersedes the direction above): minimalism means removing descriptive text. Study has no header; Lessons,
Quiz and For You sit in the top bar. The tutor (corner icon) has no starter chips or description and is the deeper-explanation
mechanism for lessons; it needs a demo to the owner. Every quiz question is timed (10 s, thin bar that does not flash) and moves on
at once after a pick, or on timeout; the fair/manipulation step was dropped (recorded as null). For You is a short lesson RIEN
writes (`POST /v1/sessions/{id}/lesson`, tutor model, persuasion off, reads only Study's own quiz misses, never the chat).

## Done (this phase, newest first)

- Arcade leftovers removed and questions stopped being a crutch (2026-11-24): confirmed via a live DynamoDB scan that no
  real session or event used the arcade path, then deleted `ARCADE`/`GAME`/`GAME_MOVE` from the enums and the code that
  checked them; banned ending a reply on a question outright (was capped at two-in-a-row) across `style.py`, the writer
  and planner prompts, and the move catalogue.

- Cost and safety pass (2026-11-21): invite codes open everything (master + 20 tester codes, daily quotas), per-route
  throttles, alarm email, a $3 site-wide daily cap, English-only enforcement, Analyse hides names, v2 reveal pages laid out,
  bubbles fit their text, stale-tab reload notice.

- Analyse (2026-11-21): a fourth menu place; paste or `.txt`, one pass, techniques not verdicts, nothing stored, no support
  resources yet (owner choice). Theme picker with six colours (since then nineteen full palettes, see DECISIONS.md). Real-model output checked once live.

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
