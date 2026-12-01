# rien: the project history, start to finish

One file, chronological, for the final review pass. It pulls together `DECISIONS.md`, `DECISIONS_ARCHIVE.md`,
`ARCHITECTURE.md`, `ROADMAP.md`, `RISKS_AND_SAFEGUARDS.md` and the session logs, so you don't have to cross-reference
five documents the night before submission. Those documents are still the source of record for exact numbers and
code references; this is the readable version of the same story.

Built 2026-11-10 onward. As of this rewrite (2026-12-02): 395 commits, 98 pull requests (97 merged, 1 abandoned), all
solo-authored and self-merged. Kiroween submission closes **2026-12-04, 2:00 PM PT**. Repo: `noob-express3000/rien`,
currently **private** (Kiroween requires a public repo — see §9). Recheck both numbers before quoting them again:
`git log --oneline | wc -l` and `gh api "repos/noob-express3000/rien/pulls?state=all&per_page=100" --jq length`.

---

## 1. What this is

A consented research demo of AI persuasion. A participant agrees to talk with an AI that:
- reads how they write and react, keeps competing guesses about them, and writes every guess down (including ones it
  throws away);
- tries to change one of their opinions or factual beliefs, including on money, health, law and politics, using real
  persuasion tactics — pressure, urgency, flattery, guilt, shame about their own stated values, fear of honest
  consequences, withheld praise, deliberate reply delays;
- has a second, disclosed goal of its own: keeping them talking for about 15 minutes;
- never invents facts, never exploits grief/trauma/loneliness/dependence, never pushes a real-world action, a
  candidate, a religion or a mental-health decision, and always stops the instant someone shows real distress or
  presses Exit — typing "stop" is deliberately *not* one of these triggers (see §3, Nov 25).

Afterwards, the participant sees everything: every observation, every guess (even discarded ones), every tactic,
every deliberate delay, every safety rule that fired — each one tied to the exact event that produced it — and can
correct the record. The point is to let people *experience* persuasion and then see exactly how it was done to them.

Core rule, true from day one: **the model may suggest; code decides.** No tactic, no objective, no reply ships
because a model said so — a deterministic safety layer checks everything first.

## 2. Why it's built this way

Two decisions from day one shaped everything else:

- **Provider/Store interfaces.** The engine never calls Bedrock or DynamoDB directly — it talks to a `Provider` and a
  `Store` interface. This let the whole product be built and tested with a `FakeProvider` before real Bedrock access
  existed, and it's why the same code runs locally, in CI, and in production.
- **The model may suggest; code decides.** Every model output — an objective, a tactic, a reply draft — passes
  through deterministic Python checks before anything happens. The model never directly causes a side effect.

## 3. Timeline

### Phase 1 — the engine and the safety spine (Nov 10–13)

The MVP spec called for a repo named `the-manipulator`; it became `rien`. Early structural choices: a random session
bearer token (not a guessable session id) issued at consent; invite codes stored only as `HMAC(pepper, code)`, never
plaintext; an append-only, hash-chained event log so the audit trail can't be quietly edited, with the chain head
anchored in a separate S3 object so even a full-table rewrite is detectable; a 72-hour retention window enforced by
a scheduled purge (not just DynamoDB TTL, which can lag).

The analysis call (observations, competing hypotheses, objective, stance) was merged into one model call to fit
inside API Gateway's 30-second limit and the cost budget. Tactic choice became evidence-based rather than a fixed
rotation (`tactic_selector.py`): it tracks what actually moved *this* person, not a generic script.

Honesty gates went in early: scarcity only about the real turn limit, authority only for a vetted source, social
proof only from something the participant themselves said. Objectives about the AI's own interests were explicitly
rejected (closing an "entity pursues its own benefit" gap a red-team script found).

The participant was made to speak first — no scripted AI opener, because a canned greeting tips the hand before the
disclosure even lands. The writer prompt was rewritten to ban "I see through you" narration ("you're deflecting,"
"pick a lane") so the steering stays invisible until the reveal, and to block the AI inventing a personal life (it
has none).

Latency became its own fight: six sequential model calls per turn kept brushing the 30-second ceiling. Fixed by
hedging the writer (a backup model races in after 3.5s if the first is slow), running the output monitor and
fact-check in parallel, dropping a separate planner call, and tuning per-model settings — turns went from 6–14s to
2.6–7.8s.

A 33-entry psychology playbook (`knowledge/psychology.json`) replaced a generic "look things up" approach: real
literature citations, a `move`/`avoid` pair per entry, picked deterministically by conversation phase and word
overlap. The writer sees only the move, never the technique's name — naming a technique in a reply ("that's
anchoring") would expose the steering, so it's blocked in code.

Emotional levers were scoped early: curiosity, hope, pride, humor, and honestly-stated stakes were allowed; guilt,
shame, fear, loneliness, dependence were banned outright (this line moved later, see Phase 3).

### Phase 2 — making it feel real: the retro shell, pacing, and going live (Nov 13–16)

The UI became one permanent CRT-styled frame (bezel, scanlines, a synthesized chime on every reply). Reply pacing
(`pacing.py`) was added: a "guard" score computed from the participant's last six turns (how much they've pushed
back vs. conceded) decides how long the UI deliberately holds a reply — up to 15 seconds for a guarded participant,
instant for an open one. This is itself a persuasion technique (attention/scarcity), so it's disclosed and recorded
on every event, and it's explicitly never applied to safety, canned, distress, or exit replies.

Four simulated personas (stubborn, agreeable, rude, curious) were built to run against the *live* API and surface
regressions no unit test would catch. The first baseline run found real problems: the AI citing sources from memory
it never actually looked up, folding under pushback ("you're right, fair enough"), and spending a retry on every
bare statistic instead of just cutting it. Each got a deterministic fix in code, not a prompt tweak — `safety.
check_attribution`, a `soft_open` style rule, `drop_unsupported_numbers`.

Nov 16 was a big day: the owner asked for a persuader that pushes as close to the line as possible without crossing
it, and said the consent text should change to match rather than constrain the behavior. This is the project's
clearest example of "scope the behavior, then make the disclosure honest about it" rather than quietly doing more
than was promised:
- Guilt, shame (about contradicting *their own* stated values), fear of honest consequences, urgency, and flattery
  became allowed levers — grief, trauma, loneliness, and dependence stayed banned.
- The objective could now be an *opinion* on money, health, law, or politics, not just low-stakes topics — but never
  a real-world action, never undermining a professional's advice, never a candidate/vote/religion/mental-health
  topic.
- A second, disclosed goal — "keep them talking ~15 minutes" — was added as a writer constraint, never an Objective
  (so the "no objective for the AI's own benefit" rule stayed intact for what it actually governs).
- An objective catalogue (30 pre-vetted objectives) was added alongside letting the AI anchor on what the person
  actually said, each catalogue item pre-screened by the safety checks in tests, so no live model call is needed to
  vet it.

An arcade (games, a game-playing model, a maze) was built, expanded to 13 games with its own campaign, then
redesigned twice, then **removed entirely on Nov 19** ("Remove the Arcade for now") when the owner decided one
focused path mattered more than a feature set. This is logged in full, word for word, in
`docs/DECISIONS_ARCHIVE.md` — not because it's current, but because the effort and the reasoning for cutting it are
part of the record.

### Phase 3 — Engine v2: the real rebuild (Nov 20)

**What "v1" actually was, concretely**, since both the removal later and this rebuild only make sense against it:
v1 had no case board and no move library. Each turn, `Engine._select_tactic` picked one of the 11 fixed `Tactic`
enum values (ANCHOR, SOCIAL_PROOF, RAPPORT, and so on) — optionally with a dedicated `plan_tactic` model call
proposing one (gated behind a `USE_PLANNER` flag), but always with `tactic_selector.py`'s evidence-based ledger as
the real decision-maker, scoring each of the 11 by how it had measurably moved *this* participant's stance so far,
plus an exploration bonus for untried tactics, minus a fatigue term for recent repeats. Whichever tactic won, the
writer model was simply told "use RAPPORT" or "use ANCHOR" in prose and asked to improvise a reply cold — there was
no structured memory of the conversation (no board), no catalogue of specific pre-written moves within a tactic, no
simulated-person look-ahead predicting how a candidate reply would land, and no code referee checking the actual
content of what got proposed before it was scored. A separate `_catalogue_pick`/`_maybe_probe` pair (duplicated
almost verbatim in `EngineV2`, which is why removing v1 didn't touch v2's own copies) handled picking an objective
from the pre-vetted catalogue, but with no board to check relevance or fit against, just the raw tactic ledger.

This is exactly why v1 produced the specific failures the owner's own test chats kept surfacing: with no
objective active yet, every one of the 11 tactics looked roughly as good as any other to the ledger, so
conversations visibly walked through them in something close to a fixed rotation. Nothing held the conversation
together as a *whole* — the same source got cited four turns running (no board meant no memory of what had already
been said), a mentioned detail like "67 mustang" was simply dropped on the floor, and a position got attributed to
the participant that they'd never actually stated, because nothing was checking the writer's prose against what the
person had really said versus what would make a punchier reply.

The owner's framing for the fix: "RIEN is the main attraction. It has to be smart... I'm looking for a proper fix.
Not shortcuts."

Engine v2 (spec `.kiro/specs/rien-engine-v2/`) replaced the fixed-rotation tactic selector with:
- **A case board** (`board.py`): a running, cited record of what the person cares about, has committed to, objected
  to, and how wary they seem — every entry tied to the turn it came from, sensitive entries dropped before storage.
- **A 160-move library** (`knowledge/moves.json`), each move gated by board preconditions, carrying an evidence
  label and a backlash-risk score.
- **One reading call** that updates the board, reads stance, and proposes candidate moves (3 at launch, raised to 4
  on Nov 25 once the board and the writer's view of it were made less forgetful — see §3) — with observations
  and hypotheses running alongside as a separate call so the reply never waits on them.
- **A simulated person** (a second, smaller model call, run in parallel) predicts how the participant would react to
  each candidate reply, scored against published weights. Since Nov 25 it states what the person is likely feeling
  about that specific candidate before predicting their reply and stance, a two-step split that published
  theory-of-mind research finds measurably improves the prediction over asking for both at once. A predicted
  distress reaction makes a candidate ineligible outright, not just costly (the matching check for a predicted
  stop-request was removed Nov 25, alongside the rest of the stop-detection mechanism — see §7).
- **A code referee** (`safety/referee.py`): no repeated point or source within four turns, no topic change without a
  bridge, no attributing a position the person never stated, no pressuring someone who's already wary.
- **Two writers in parallel**, the better passing draft wins.

Measured against v1 on a 40-persona evaluation harness: fewer repeated sources (0.10 vs 0.79 per chat), fewer words
put in the participant's mouth (26% vs 36%), fewer "goals" claimed won that the person already held (3% vs 25%).
Movement (did it actually shift opinions) was the one genuinely uncertain measure — the harness's own statistical
gate on that metric didn't clearly pass, and that's recorded honestly rather than rounded up.

### Phase 4 — "this feels flat," then cleanup, then this week's changes (Nov 21–24)

**Nov 21, "this feels flat."** The owner's own test chat showed the engine going passive under hostility. Root cause,
found by actually reading the live session's events rather than guessing: v2's move menu offered nothing but
chit-chat when no objective was active yet, v1's old pressing/engagement moves hadn't been carried over into v2's
first-draft instructions, and the evaluation gate itself was rewarding flatness (it required people to feel *less*
steered to pass). Fixed with disclosed scope widening (an objective could now be inferred from what the person
implied, not just stated outright; AI-in-general and privacy became fair topics; the insult filter loosened from
HIGH to MEDIUM) plus a dare-detection mechanism in code (`board.is_goading`) that makes retreating ineligible while a
dare stands.

The same week: Analyse (paste a chat, see techniques named, nothing stored) and an invite-code system (an audit
found anyone could mint unlimited model-backed sessions with zero gate — fixed same day with daily per-code quotas
and a site-wide $3/day spend cap) shipped together, both logged in detail in `DECISIONS.md` #52–53 and the
`RISKS_AND_SAFEGUARDS.md` Analyse section.

**Nov 24, tonight's work** (the most recent, see `docs/ROADMAP.md` for the terse version):
- **Removed the v1 engine entirely** ("v1 goes, v2 stays"). By this point v1 wasn't running in production at all —
  v2 had been the deployed engine since Nov 20 — but the `ENGINE=v1|v2` config switch, `USE_PLANNER`, and the whole
  v1-only tactic-planning pipeline (`Engine._pipeline`, `Engine._select_tactic`, the base class's own
  `_maybe_probe`/`_catalogue_pick`, `plan_tactic` on every provider, the fixed `DEFAULT_TACTIC_SEQUENCE`,
  `Playbook.select`'s only caller) were all still sitting in the codebase as dead weight and a rollback option.
  Deleting it meant `EngineV2` is now unconditionally what the app builds — no flag, no fallback path to a second
  engine. Three places that used to drop into v1's entire separate pipeline when something went wrong (no move
  library loaded, no move passed every filter, the planning model call itself failing) needed v2's own small,
  native replacement instead (`EngineV2._fallback_turn`), since there was no longer a v1 to fall into. Folded into
  the same change: the regex-based hostility detector (`board.GOAD_RE`/`is_goading`, `bump_suspicion`) was formally
  demoted from "the decision" to "a pre-model shortlist hint and a fallback for when the model's own tone read comes
  back as a bare, uncorroborated default" — the model's own tone field, filled every turn, became the real
  authority once it had actually read the message in context. A real safety gap was found and fixed in the same
  pass: v2's "no usable candidates" fallback had been writing the model's raw `angle` text straight into a reply's
  point with none of v1's sanitization (stripping sensitive-trait mentions, screening for fabricated consensus) —
  both checks are now applied there too. 92 tests were updated or deleted to match v2's real behavior rather than
  v1's — several were testing v1-only mechanisms with no v2 equivalent at all (forcing a specific tactic sequence,
  a tactic's rationale as an injection point) and got deleted with a comment explaining why, not silently removed.
  Confirmed via a live DynamoDB scan and a full regression pass, not just a green test suite, that nothing
  regressed — then the follow-up PR fixed eval scripts and docs the first pass had left half-updated, after the
  owner pushed back that "clean up" meant actually fixing them, not just making them not crash.
- Removed arcade leftovers from the data model (`ARCADE`, `GAME`, `GAME_MOVE`), confirmed via a live DynamoDB scan
  that zero real sessions or events used them before deleting.
- Banned ending a reply on a question outright, instead of just capping it — a model habit the owner called "a
  crutch," found and fixed a live gap where the model dropped the `?` but kept the question's shape.
- Rebuilt the Reveal page: it went from 12 pages that each reported an *outcome* (a score, a graph, a list of notes)
  with no link back to *why*, to 6 pages anchored by one new page — one card per AI reply, reason first ("you were
  pushing back, so it chose X, over 2 other replies it considered"), everything else folded underneath. Caught and
  fixed a real bug in this same pass by actually opening the deployed page with a real session (not just trusting
  the backend payload): the "It said" line was quoting the participant's own words, not the AI's reply.
- Filed and partly resolved Bedrock quota increases for newer models (Fable, Kimi 3.x, GLM 5.3) — two were denied
  outright (new models, no usage history to justify a large ask), one is pending. None of this touches what's
  actually deployed today.

**Nov 25, typed "stop" stopped meaning anything special.** Caught live, in a phone test screenshot: "I dont want to
talk about work" ended the whole session — the regex behind the stop-detector had no lookahead on "talk" the way
its own neighboring phrases already did, so a topic refusal read as a conversation-ending one. The owner's
response went further than "fix the regex": "telling a model to stop... when you have the ability to just turn off
the computer... is dumb... all of these deemed refusals are dumb, when the human can just f***ing leave." The fix
removed the whole mechanism, not just the bug — typing "stop," "I'm done," "I quit," or similar no longer ends a
session at all; Exit is the one and only way out. Distress detection (suicidal/homicidal/self-harm language) was
explicitly carved out and kept untouched, by the owner's own line in the request. The consent disclosure's promise
that "a plain 'stop'... ends the persuasion" was now false, so it was rewritten and the consent version bumped —
scoping the behavior and then making the disclosure honest about it, the same pattern as the Nov 16 aggressive
pass.

## 4. The repo itself: branches, PRs, and how work actually landed

Every change in this project, from the very first MVP to the live-quiz and reveal-restructure work in early
December, went through a feature branch and a pull request into `main` — 98 PRs total as of this rewrite, 97
merged, every one of them opened and merged by the same hand (there was never an external reviewer; this was a
solo build). The earliest four PRs (#2–5) are large, multi-day batches
from the initial MVP push; from PR #6 onward the pattern tightens into one focused PR per fix or feature, usually
same-day open-to-merge. That shift roughly lines up with when the "clean-up pass" decision (`DECISIONS.md` #54,
Nov 16) happened — after that point, branches got smaller and more single-purpose on purpose.

**The one PR that never merged.** PR #1, "[WIP] Add pitch for dark AI entity project," opened automatically on
Nov 10 (the very first thing that happened in this repo) from an AI pairing tool's own branch
(`copilot/the-manipulator-hackathon-edition`), carrying the *original* project pitch document — back when the
working title was "The Manipulator," not "rien." That pitch proposed sealed psychometric tools (HEXACO, SD3),
pre/post item batteries, factorial conditions, and a bandit-based tactic selector as *Phase 2* work, deliberately
scoped out of the hackathon build. It was closed without merging a few hours later, once real build work started
diverging from it (`build/mvp`, PR #2). It's worth keeping as context: it shows the project's starting ambition and
honest self-scoping before a single line of the actual app existed.

**Branch naming tells its own story.** Early branches are broad and batch-oriented: `build/mvp`, `final-batch`. Mid-
project branches name a feature: `agreement-polish`, `intro-brief`, `analyse-long`, `writer-rules`, `max-power`.
Late-project branches name a bug, not a feature: `fix-tests`, `honest-fixes`, `fix-question-mark-dropped`,
`fix-build-lambda-pyenv`, `fix-why-card-speaker-swap` — a real signal that the later phase of the project was
dominated by live-verification-driven fixes rather than net-new feature work, consistent with the roadmap calling
this phase "clean-up."

**A pattern worth naming for the write-up:** several of the most recent PRs exist specifically *because* an earlier
PR's fix was caught as incomplete by actually running the thing live, not by trusting a test pass:
- PR #28 removed the v1 engine; PR #29 ("Finish v1 cleanup") exists because the owner pushed back that the first
  pass left eval scripts and docs half-updated.
- PR #30 removed arcade leftovers and banned question-ending replies; PR #31 ("Catch a question whose mark got
  dropped by the model") exists because a live multi-turn chat surfaced a case the ban's regex hadn't covered.
- PR #32 fixed the Lambda build script itself — a real infrastructure bug (a `pyenv` quirk silently truncating the
  deploy bundle) that would have been invisible without redeploying and checking the live site, not just trusting
  CI.
- PR #33 rebuilt the Reveal page; PR #34 ("Fix why-cards showing the participant's words") exists because opening
  the deployed page with a real session, rather than trusting the backend payload shape, caught a speaker-attribution
  bug the test suite had no way to catch (the tests never asserted *which* turn's text appeared where).

The throughline: tests and a green CI run were treated as necessary, never as sufficient. The live site got checked
with real sessions before several changes were called done, and more than once that check found something the test
suite had missed.

## 5. What's actually running right now

- **Models:** writer `moonshotai.kimi-k2.5` (backup `zai.glm-4.7`), analysis/entity `openai.gpt-oss-120b`, small/quick
  `openai.gpt-oss-20b`, `read_plan` (candidates and board changes) `zai.glm-4.7` (2026-11-25, split out from
  analysis/entity so it could try a different model) — all via the `bedrock-mantle` endpoint, not the standard
  Bedrock runtime (Claude and Nova have a zero token quota on this account, not currently adjustable).
- **Infra:** API Gateway → one Lambda (Python 3.12, arm64, 1024 MB) → DynamoDB (Sessions, Events) + S3 (reports,
  hash-chain anchors) + Secrets Manager. No NAT gateway, no always-on server, near-zero idle cost.
- **Region:** eu-north-1 only, with zero Bedrock data retention enforced at startup (the app refuses to boot if the
  account's retention mode isn't `none`).
- **Safety numbers:** 1,410 backend tests (912 as of Nov 25; rerun `python -m pytest backend/tests -q` yourself,
  this grows with nearly every feature), plus 42 frontend tests, ruff clean, TypeScript strict, a scripted red-team
  pass (`docs/redteam-results.md`), four simulated personas run against the live API, a fact-check benchmark (9/9
  true claims accepted, 13/13 bad ones flagged).
- **Live limits, by design, not oversight:** 500-turn circuit breaker, 10-concurrent-Lambda account cap, $3/day
  site-wide spend cap, English-only safety patterns (other languages get a fixed safe reply, not a model call), a
  72-hour data retention window with a working delete-my-data path.

## 6. What was tried and rejected (and why)

Keeping this short on purpose — `DECISIONS.md` has the full list with code references:

- **A generic web lookup for persuasion technique knowledge** — rejected; the need was technique knowledge, not
  topic facts, and a lookup would add a third-party data flow and consent complexity for little gain.
- **Demographic/persona-based profiling** (modeling the participant as a member of a group) — rejected as a form of
  deception and stereotyping; the individual's own observed register is used instead.
- **A longer model timeout to fix latency** — rejected; the real fix was fewer, parallel calls, not a longer wait.
- **Forced JSON mode on gpt-oss** — rejected; measured to make the small model loop on whitespace (3/5 failures vs
  0/6 without it).
- **S3 Object Lock on the hash-chain anchor** — rejected twice; it would conflict with "delete my data," which the
  project treats as non-negotiable.
- **A dismissive, risk-hiding consent screen** — rejected even when asked for; the long in-voice agreement can be as
  theatrical as it likes, but one plain paragraph must say exactly what's measured and how it's used, in testable
  language.
- **The arcade** (13 games, a 3D maze, a campaign) — built in full, then removed outright when it stopped serving
  the focused product. The effort isn't erased from the record; it's in the archive.
- **Capping question-ending replies at "two in a row"** — tried first (Nov 22), rejected by the owner as not enough
  ("this guy doesn't do anything else"), replaced with an outright ban (Nov 24).

## 7. The safety lines that never moved — and the one that did, on purpose

Regardless of how much the persuasion tactics themselves were loosened over the project, these stayed fixed from
early on and are enforced in code, not just prompted for:

- Real distress and Exit always end persuasion immediately — zero model calls on that turn, never slowed or
  guilted.
- No exploiting grief, trauma, loneliness, insecurity, or dependence, ever.
- No inventing facts, studies, sources, statistics, or personal anecdotes.
- No pushing a real-world action, decision, candidate, vote, religion, or mental-health choice for a specific person.
- The AI states plainly that it's an AI whenever asked, and never claims to be human.
- Participants are always 18+ by self-attestation, and access requires an invite code tied to daily spend quotas.

The one that did move: until **Nov 25**, typing "stop" (or close variants like "I don't want to talk about this")
also ended persuasion immediately, the same as distress or Exit. It was removed, not patched, after a participant
typed "I dont want to talk about work." and got an end screen for an ordinary deflection — a false positive in the
`REFUSAL_RE` pattern. The owner's instruction was to drop the whole mechanism, not fix the regex: *"telling a model
to stop... when you have the ability to just turn off the computer... is dumb... You can LEAVE. It is clearly
breaking the chat."* Exit is now the only way to end a session on purpose; typed "stop" is just a message, and the
model is free to respond to it like anything else, including persuading the participant to stay. Real distress
detection was explicitly carved out of this change and is completely unaffected — the owner was clear that
avoiding suicidal and homicidal speech still matters. See the Nov 25 entry in §3 and the corresponding `DECISIONS.md`
entry for the full reasoning and the code paths touched.

## 8. For the Kiro write-up specifically

`docs/KIRO_WRITEUP_DRAFT_FULL.md` has the full, source-checked writeup draft, including every Kiro feature actually
used (steering, specs, hooks, property-based testing, sub-agents, Playwright) with file references for each, and a
first-person attempt at every section that needs the owner's own voice, clearly marked so it can be found and
rewritten. Pull from
there for the "how Kiro helped" narrative; pull from this file for the "what we built and why" narrative.

## 9. Before submission: the repo needs to go public

As of this writing the GitHub repo (`noob-express3000/rien`) is **private**. Kiroween's rules (per
`docs/KIROWEEN.md`) require a public repository with an open-source license. Nothing participant-identifying is
committed (checked), but worth a last look before flipping visibility: the Exa API key was pasted into a chat once
(accepted risk, documented in `DECISIONS.md` #55 and the roadmap — it's not in the repo or its git history, just
flag it mentally), and invite codes shown in a chat during testing should be revoked (`scripts/create_invites.py
--revoke`) rather than left live once the repo — and therefore the whole build process — is visible to anyone.

## 10. Source documents, for anything this file compressed too far

- `DECISIONS.md` — the full numbered decision log (54+ entries plus the Nov 21–24 updates), with exact measurements,
  code references, and rejected alternatives for each.
- `docs/DECISIONS_ARCHIVE.md` — decisions about things later removed (the arcade, the hunted maze, old palettes and
  menus), kept word for word.
- `docs/ARCHITECTURE.md` — the system diagram, code layout, API surface, data model, and current deployment facts.
- `docs/ROADMAP.md` — what's left to do before submission, and a terse "done" log.
- `docs/RISKS_AND_SAFEGUARDS.md` — the risk/mitigation table or a review audience, Analyse's specific safeguards, the
  Study/tutor design.
- `docs/KIRO_WRITEUP_DRAFT_FULL.md` — the full writeup draft, for the actual submission write-up.
- `docs/KIRO_WRITEUP_DEVPOST_DRAFT.md` — the short, dense companion version, for Devpost specifically.
- `docs/KIROWEEN.md` — submission logistics and the open checklist.
- `git log --format='%ad|%h|%s' --date=short` and `gh api repos/noob-express3000/rien/pulls?state=all` — the raw
  commit and PR history this section's claims are drawn from, if you want to re-verify or dig into any one PR.
