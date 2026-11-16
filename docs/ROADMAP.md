# Roadmap (as of 2026-11-16)

Submission window closes **2026-12-04** (official 2026 rules not yet verified by a human).
Rule (owner): fix open issues before building new features. Status key: DONE / OPEN / PLANNED / IDEA / CUT / BLOCKED.

## Open issues

"Here" means it can be fixed and tested without AWS; "live" needs the deployed models; "owner" needs a person.

| # | Issue | Needs | Notes |
|---|---|---|---|
| 1 | `scripts/e2e_ui.py` has not run since the UI was rebuilt (the Playwright Python driver cannot start in the build sandbox: missing `libatomic`) | owner | Run it on a normal machine; it also regenerates the screenshots |
| 2 | Sounds (drone, click, chime, stamp, sting) have never been heard by a person | owner | Listen once |
| 3 | Exa API key was pasted in a chat | owner | Rotate it |
| 4 | "New" chat needs a fresh one-time invite code, so a returning user hits a dead end | owner decision | One code per person, or per session? |
| 5 | Ethics review and competition rules not verified | owner | Before inviting anyone |
| 6 | Knowledge sources (11) and psychology citations (37) not re-checked by a person | owner | Then set `last_checked` |
| 7 | Hash-chain anchor: the same Lambda role can write the table and the anchor | AWS | S3 Object Lock is the fix |
| 8 | Claude and Nova quota is 0 and not adjustable | AWS | BLOCKED; support case open. The app does not use them |
| 9 | Latency: slowest turns reach 24 to 27 s against API Gateway's 30 s | design | Consider fewer sequential calls or a longer-limit front door |
| 10 | Canned replies 1% to 5% across runs, mostly the turn timer | design | Depends on 9 |
| 11 | The canned fallback line is bland and identical every time | here | Needs a small set of in-voice neutral lines |
| 12 | About half of rejected objectives are "not grounded in anything they said": wasted analysis calls | here | Tighten the extractor prompt or pre-filter |
| 13 | Pressing moves show in only about 8% of replies by phrase count (every reply is told to press) | owner + here | Your annotations say whether the writer is ignoring the instruction |
| 14 | Catalogue weights, the 0.6 threshold and the 30 items are untuned guesses | owner + here | Tune on real transcripts and your annotations |
| 15 | Idle nudges, message bursts, a stuttering typing indicator | feature | Needs a client timer and a new endpoint; the owner called it another iteration |
| 16 | EULA-style consent popup (once per user, readable from the repo) | feature | The consent text is now accurate on its own; a long, in-voice popup is fine as long as the plain disclosure stays |
| 17 | Real participants: every number comes from a simulated user (a model) | owner | The simulation finds regressions, not how people react |
| - | Safety patterns are English-only | accepted | Documented in `MODEL_CARD.md` |

## Done (since 2026-11-15)

- Reply holds, bubble reshaping, moves, engagement tally and concessions shown in the reveal; guard level survives a reload.
- "Caught you?" flag with tactic chips and a stamp; the "think it's working on you" hint is gone.
- Source credit only from this turn's notes (`check_attribution`); leading concessions cut in code; lone bare figures cut in code.
- Guardrail v7 (financial topic detect-only) plus `directive_advice` in code; fact-check only blocks FALSE or UNSURE figures/sources.
- Time-budget fallback: a draft that already cleared every code rule is sent if time runs out.
- Prices for Kimi K2.5 and GLM 4.7 in `infra/cdk.json`.
- Aggressive pass and consent v2026-11-15.1; second goal (engagement) and wider arsenal, consent v2026-11-16.1; objective catalogue, probes, scoring, ladder and stall switch, consent v2026-11-16.2.
- Full logging of discarded observations and guesses (sensitive ones stay in the log, hidden from the results page).
- Simulated participants against the live API (`scripts/simulate.py`) and six live scenarios on the current models.
- Clean-up pass (DECISIONS #54): `safety/` package, engine split, reveal sections, frontend split, dead code and files removed.
- Red-team script fixed a gap the scope change had opened (a behaviour written in the present tense passed as an opinion): `_BELIEF_RE`.

## Core product (rien: "The Manipulator")

| Item | Status |
|---|---|
| Consent, Exit, stop phrases, hash-chained event log, reveal, case file | DONE |
| Real AI on AWS (Bedrock "mantle"): Kimi K2.5 writer, GLM 4.7 backup, gpt-oss-120b analysis and fact-check, gpt-oss-20b monitor | DONE (pinned in `infra/cdk.json`) |
| Participant speaks first; style mirror; private plan per reply; 37-entry psychology playbook | DONE |
| Exa topic research | DONE (rotate the key: open issue 3) |
| Topic offers as a named move (`topic_probe`), not a new Tactic | DONE |
| RIEN messaging the user unprompted when they go idle | PLANNED (open issue 15) |

## Planned: "Rien OS" (retro computer shell) and arcade

Mockups: `docs/mockups/` (`rien-os.png`, `select.png`, `fight.png`). Early, outdated drafts: the fighter is cut, and the layout and sprites will be redrawn by the owner.

| Item | Status |
|---|---|
| Sprites: code-drawn 16x16 test sheet (`docs/mockups/sprites-test.png`) approved by the owner; weak ones get a polish pass when building | DONE (draft approved) |
| CRT frame, three-pane layout, click and reply sounds, hidden scrollbars | DONE (Arcade and Quiz menu entries are inert) |
| Retro OS shell: boot sequence, keyboard shortcuts, reduced-motion switch | IDEA |
| Dr. Nefarious series intro (about 8 s, played once per session, with SKIP) | UNFINISHED: brief and prompts in `docs/mockups/dr-nefarious-intro.md`; video and audio to be generated by the owner (ElevenLabs) |
| Quiz: "Spot the Tactic" (name the technique; persuasion vs manipulation; live round vs the AI; blind-spot summary with sources) | IDEA |
| Unfair quick games with a visible "director" ticker and a grit bar: peeking rock-paper-scissors, shell game, claw/ring toss, whack-a-mole, rigged blackjack | IDEA |
| Changing maze (walls move to counter your route) | IDEA |
| Flagship: trap-corridor platformer (traps placed against your habits; persistence wins) | IDEA |
| Shared "Resistance Rating" across chat, quiz and games | IDEA |
| Fighter game, racing, Uncharted-style 3D | CUT |

## Competition deliverables

| Item | Status |
|---|---|
| Demo video (under 3 minutes last year) | OPEN |
| Kiro usage write-up (mandatory) | OPEN (owner will write) |
| Ethics approval and rules verification | OPEN |

## Constraints to remember

- Intro video must stay under about 3 MB (Lambda and API Gateway response cap about 6 MB), play once per session, be skippable, and start from a click (browser audio rules).
- The AI cannot run per frame (replies take 5 to 10 s); in games it only adjusts difficulty between rounds.
- The games are unfair by design but always winnable: persistence (grit) must pay off.
