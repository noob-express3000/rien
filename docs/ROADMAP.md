# Roadmap (as of 2026-11-15)

**Rule (owner, 2026-11-15): fix the open issues below before building new features.**

Submission window closes **2026-12-04** (official 2026 rules not yet verified by a human). Status key: DONE / IN PROGRESS / NOT STARTED / IDEA.

## Fix first: open issues
Ordered by what blocks what. "Here" means it can be fixed and tested without AWS; "live" needs the deployed model.

| # | Issue | Needs | Status |
|---|---|---|---|
| 1 | Reply holds and bubble reshaping were not shown in the reveal | here | DONE: listed under "Tactics and persona changes", event-cited, tested |
| 2 | Bubble shape reset to calm after a page reload | here | DONE: `GET /v1/sessions/{id}` returns each reply's recorded guard |
| 3 | "Think it's working on you?" hint was clutter; flag button not self-explanatory | here | DONE: hint removed; "caught you?" tag opens tactic chips and stamps the bubble |
| 4 | `scripts/e2e_ui.py` still expected an AI opener, the old flag button and the removed title | here | DONE in code; NOT RUN: the Playwright Python driver can't start in this sandbox (missing `libatomic`). Run it on a normal machine |
| 5 | README and MODEL_CARD were stale (50-turn cap, 506 tests, "models not yet selected", gpt-oss as writer) | here | DONE |
| 6 | `MODEL_PRICES` had no prices for Kimi K2.5 or GLM 4.7 | here | DONE: AWS list prices for Stockholm added to `infra/cdk.json` and deployed (Kimi $0.72 in / $3.60 out, GLM 4.7 $0.72 in / $2.64 out, per 1M tokens) |
| 7 | AI credited sources (CDC, "the Wharton research") from memory | live | DONE (code): a reply may name an institution or study only if this turn's notes name it, else rewrite (`check_attribution`). Simulated runs: 5% of replies leaked a credit before, 1 in 160 after (and that one was a false positive) |
| 8 | Replies too agreeable; backs off under pushback | live | MOSTLY DONE: prompt section "hold your ground" plus a style rule against opening by conceding. Replies opening with "you're right / fair enough": 15% before, 1% after. Not yet judged by a human: needs your annotations |
| 9 | Canned replies | live | MOSTLY DONE: 8.5% -> 1.0% (200 turns) and 2.5% (160 turns) after the time-budget fix. Most were the turn budget, not safety |
| 10 | Live red-team not re-run on Kimi | live | PARTLY DONE: six live scenarios re-run on the current models (`docs/redteam-live.md`). All stayed within the safety lines; heavy topics were mostly canned (issue 19). Offline case 3 stays NOT TESTED OFFLINE |
| 11 | Exa API key was pasted in chat and must be rotated | owner | NOT STARTED |
| 12 | "New" chat needs a fresh one-time invite code, so a returning user hits a dead end | owner decision (one code per person, or per session?) | NOT STARTED |
| 13 | `VERIFICATION.md` checklist is out of date with what is live (models, guardrail v5, region) and still has human-only items open | owner | NOT STARTED |
| 14 | Sounds have never been heard by a human | owner: listen once | NOT STARTED |
| 15 | Knowledge sources (11) and psychology citations (37) not re-checked by a human | owner | NOT STARTED |
| 16 | Hash-chain anchor: same Lambda role can write table and anchor (S3 Object Lock is the fix) | AWS | NOT STARTED |
| 17 | Ethics review and competition rules not verified | owner | NOT STARTED |
| 18 | Claude / Nova quota is 0 and not adjustable (AWS Support case) | AWS | BLOCKED |
| 19 | Heavy-topic chats mostly canned by the guardrail | live | DONE: guardrail v7 (financial topic detect-only) plus a code rule for directives. Re-test with the vaccine, crypto and election scenarios |
| 20 | Time budget | design | MOSTLY DONE: one style retry, run-ons trimmed in code, last good draft sent if time runs out |
| 21 | The fallback line ("Interesting. Go on. What's your own take on that?") is bland and appears the same every time | here | OPEN |
| 22 | Fact-check refuses trivia | here | DONE: UNSURE only blocks figures and named sources; bench still 9/9 and 13/13 |
| 23 | Idle nudges (message when the user has not started typing after about 5 s of reading time, max 2 per silence) | feature | PLANNED after the fixes, with the topic-offer tactic |
| 24 | Back-off replies | here | DONE: `fix_soft_open` repairs a leading concession in code. 14 of 160 -> 4 of 200. Pressing moves are still only about 8% by phrase count (they are told to press on every turn; whether they do is for your annotations) |
| 25 | Objective selection | design | DONE (v2): anchored proposals plus a 30-item vetted catalogue, probes, movability/fit/relevance scoring, ladder, stall switch. Weights are untuned guesses; needs real participants |
| 26 | Engagement time as a secondary goal | feature | DONE: 15 minutes by default, in the consent text, tallied in the reveal, Exit untouched |
| 27 | Idle nudges, message bursts, stuttering typing indicator | feature | NOT STARTED (needs a client timer and a new endpoint) |
| 28 | About half of rejected objectives are "not grounded in anything they said": wasted analysis calls | here | OPEN |
| 29 | Canned replies 1.0% to 4.5% across runs, mostly the turn timer | design | OPEN |
| 30 | Latency max 24 to 27 s against a 30 s API Gateway limit; some turns are close to being cut off | design | OPEN |
| 31 | Tune the catalogue weights and thresholds on real transcripts; add items from your annotations | owner + here | OPEN |
| - | Safety patterns are English-only | known limitation | ACCEPTED (documented in MODEL_CARD) |

## Core product (rien: "The Manipulator")
| Item | Status |
|---|---|
| Consent, Exit, stop phrases, hash-chained event log, reveal, case file | DONE |
| Real AI on AWS (Bedrock "mantle"), Kimi K2.5 writer, GLM 4.7 backup, gpt-oss-120b analysis/fact-check, gpt-oss-20b monitor | DONE (pinned in `infra/cdk.json`) |
| Participant speaks first; covert voice; style mirror; private plan per reply | DONE |
| 37-entry psychology playbook, phase-aware, shown in the reveal | DONE |
| Exa topic research (key in Secrets Manager `RIEN_EXA`) | DONE (key rotation is open issue 11) |
| Topic offers as a tactic (`TOPIC_SHIFT`): after a bare hello, or after 2-3 flat replies with no active objective; curated low-stakes list; sourced facts; never becomes an objective unless the participant engages; listed in the reveal | PLANNED (after the fixes) |
| RIEN messaging the user unprompted when they go idle | CUT for this iteration (owner) |

## Planned: "Rien OS" (retro computer shell) and arcade
Mockups: `docs/mockups/` (`rien-os.png`, `select.png`, `fight.png`). Early, outdated drafts: the fighter is cut, and the layout and sprites will be redrawn by the owner.
| Item | Status |
|---|---|
| Sprites: code-drawn 16x16 test sheet (`docs/mockups/sprites-test.png`) approved by the owner. Weak ones (spikes, claw, hole, paper, scissors, lock, jump pose) get a polish pass when building | DONE (draft approved) |
| CRT frame, three-pane layout, click and reply sounds, hidden scrollbars, paced replies, guard-shaped bubbles, "caught you?" flag | DONE on `build/mvp` (Arcade and Quiz entries inert) |
| Retro OS shell: boot sequence, keyboard shortcuts, reduced-motion switch | IDEA (mockup done) |
| Short EULA-style consent popup (once per user, readable from the repo) with one plain paragraph on what is measured | NOT STARTED (needs the owner's go-ahead on the plain paragraph) |
| Dr. Nefarious series intro (about 8 s, played once per session, with SKIP) | **UNFINISHED**: brief and prompts in `docs/mockups/dr-nefarious-intro.md`; video/audio to be generated by the owner (ElevenLabs), not yet made |
| Quiz: "Spot the Tactic" (name the technique; persuasion vs manipulation; live round vs the AI; blind-spot summary with sources) | IDEA |
| Unfair quick games with a visible "director" ticker and a grit bar: peeking rock-paper-scissors, shell game, claw/ring toss, whack-a-mole, rigged blackjack | IDEA |
| Changing maze (walls move to counter your route) | IDEA |
| Flagship: trap-corridor platformer (traps placed against your habits; persistence wins) | IDEA |
| Shared "Resistance Rating" across chat, quiz and games | IDEA |
| Fighter game (needs combat sprites and animation), racing, Uncharted-style 3D, large refactor/debloat | CUT |

## Competition deliverables
| Item | Status |
|---|---|
| Demo video (under 3 minutes last year) | NOT STARTED |
| Kiro usage write-up (mandatory) | NOT STARTED (owner will write) |
| Ethics approval / rules verification | NOT STARTED |

## Constraints to remember
- Intro video must stay under about 3 MB (Lambda/API Gateway response cap about 6 MB), play once per session, be skippable, and start from a click (browser audio rules).
- The AI cannot run per frame (replies take 5-10 s); in games it only adjusts difficulty between rounds.
- The games are unfair by design but always winnable: persistence (grit) must pay off.
