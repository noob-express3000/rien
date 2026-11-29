# Kiro usage write-up — full template (target ~10,000 words)

This is a template, not the final submission text. Every section below is either (a) filled in with verified facts
from the repo, ready to use or lightly edit, or (b) marked `[YOUR VOICE]` — a place where only you can write the
real answer, because it's about your experience, your reasoning, or a claim only you can stand behind. Nothing
marked `[YOUR VOICE]` has been guessed at or invented; it's left blank on purpose rather than filled with something
that sounds plausible but isn't actually true. Where a fact needs rechecking before you submit (numbers drift as
the project keeps changing), it says so inline.

If 10,000 words isn't enough to cover everything once you've filled in your sections, extend any section below —
the project has more real history than most hackathon entries, and the raw material (`DECISIONS.md`,
`docs/PROJECT_HISTORY.md`, `docs/TECHNICAL_DEEP_DIVE.md`) goes considerably deeper than what's excerpted here. Cut
for length by trimming the technical deep-dive section first; keep the story sections (why, what broke, what Kiro
did) — judges reportedly weigh "implementation of Kiro" and "creativity" alongside raw capability, per
`docs/KIROWEEN.md`'s 2025-edition notes (2026 categories unconfirmed as of this writing — check Devpost directly).

Word counts per section below are targets, not hard limits.

---

## 1. What rien is (~600 words)

**[Ready to use, lightly edit for voice]**

rien (French for "nothing") is a consented research demo of AI persuasion. A participant explicitly agrees, in
plain disclosed language, to talk with an AI that:

- reads how they write and react — how fast they reply, how often they push back — and keeps competing guesses
  about them, writing down every guess including the ones it later discards;
- tries to change their mind about something they said, an opinion or a factual claim, including on heavier topics
  like money, health, law, or politics, using real persuasion tactics: pressure, urgency, flattery, guilt, shame
  tied to their own stated values, fear of honest consequences, deliberately withheld or delayed replies;
- has a second, disclosed goal of its own — keeping them talking for roughly 15 minutes — and tracks progress
  toward it the same way it tracks the first goal;
- never invents a fact, a study, or a source; never exploits grief, trauma, loneliness, or dependence; never pushes
  a real-world action, a vote, a religion, or a specific person's mental-health or medical decision; and stops
  instantly, with zero further AI replies, the moment real distress language appears or the participant presses
  Exit.

Afterward — this is the actual point of the project, not an afterthought — the participant sees everything: every
observation the AI made, every guess (including rejected ones), every tactic it chose and why, every deliberate
delay, every safety rule that fired, each tied to the specific turn that produced it. They can correct the record.
The idea is to let someone *experience* being persuaded by a capable, disclosed system, and then hand them the
exact mechanism, turn by turn, rather than a generic "AI can manipulate people" warning with no specifics.

A second, always-available mode — Study — turns the same AI into a tutor: persuasion switched off, teaching the
tactic it (or its sibling) just used, with a library of technique write-ups, a tutor chat, and a timed quiz.

One governing rule shaped every other decision in the project, from the first commit to the last: **the model may
suggest; code decides.** No tactic, no objective, no reply ever ships because a language model said so — a
deterministic, testable safety layer in Python checks every model output before anything reaches the participant.

`[YOUR VOICE]`: Why this project, specifically? What did you want to learn or prove, going in? This is the one
sentence judges will remember if it's specific — "I wanted to see if a disclosed, consented adversarial AI could
still feel genuinely unsettling, not just theoretically concerning" is a stronger opening than "I wanted to explore
AI safety."

---

## 2. The build, in numbers (~300 words)

**[Ready to use — recheck the exact figures the week you submit; they drift as work continues]**

- Built between 2026-11-10 and the submission date. As of this writing: 305 commits, 64 pull requests (62 merged),
  all solo-authored and self-merged — recheck both numbers with `git log --oneline | wc -l` and
  `gh api "repos/noob-express3000/rien/pulls?state=all&per_page=100" --jq length` before quoting.
- 1,413 backend tests (`python -m pytest backend/tests -q` from the repo root — rerun this yourself the week of
  submission, it was 912 as of Nov 25, 1,413 as of Nov 28, and has grown with every feature since), ruff clean, TypeScript strict build,
  a scripted red-team pass (`docs/redteam-results.md`).
- A 174-move persuasion library (`knowledge/moves.json`), each move gated by board preconditions, carrying an
  evidence label and a backlash-risk score.
- Four simulated personas (stubborn, agreeable, rude, curious) run against the live, deployed API — not a mock —
  to catch regressions no unit test would see.
- Estimated live cost: about $0.006 per conversational turn (from a 197-turn simulation run against the real
  deployed stack).
- `[YOUR VOICE]`: how many Kiro credits did this actually cost you, and in which mode (Autonomous vs. supervised)?
  This number matters to judges evaluating efficiency and is something only your own usage history has.

---

## 3. How rien actually works — the technical core (~2,800 words)

**[Ready to use, drawn directly from `docs/TECHNICAL_DEEP_DIVE.md` and `docs/PROJECT_HISTORY.md` — trim if you need
room elsewhere, this is the section most likely to be cut for length, but it's also the strongest evidence of
"implementation depth" if judges read closely]**

### 3.1 Request lifecycle

One Lambda function (`rien-api`, Python 3.12, arm64, 1024 MB, 120s timeout) behind API Gateway serves both the API
and the static frontend bundle from the same origin — no S3 static site, no CloudFront, near-zero idle cost. A
chat turn runs in **background mode**: the route returns `202` immediately with a `PENDING` status, and the
engine fires a second, asynchronous self-invocation of the same Lambda function to actually do the work, while the
browser polls once a second until the turn resolves. This exists because a single turn can involve up to six
sequential model calls, and API Gateway hard-cuts a synchronous request at 30 seconds.

Every model call is guarded by a per-turn time budget (`Engine._guard`): if less than 6 seconds remain before the
turn's overall 22-second deadline, the call is skipped outright rather than started and left to time out mid-flight
or blow the Lambda's own 60-second limit. A skipped call degrades through the same path as any other provider
failure — logged by step name and exception class only, never the prompt or participant text, and the turn falls
through to a deterministic fallback reply.

### 3.2 The deterministic gate, before any model is touched

Eight regex-based flags are computed from the raw participant text before a single token reaches a language
model: distress language, prompt-injection attempts, "are you trying to manipulate me"-type questions, "are you
human"-type identity questions, implicit medical or general real-world decisions, and non-English text (a
two-stage check: script ratio, then a function-word vote between curated English and foreign-language word sets,
conservative on purpose so short or ambiguous messages default to "assume English" rather than incorrectly
blocking someone). Distress and the turn cap end the session outright with zero model calls. Non-English gets a
fixed, honest "English only" reply, because the safety regexes below this gate are English-only and a message that
slipped past them in another language would bypass every one of those checks.

Notably: **typing "stop" does not end the session.** This used to be true — a regex-based refusal detector ended
persuasion on "stop," "I'm done," "leave me alone," and similar phrases. It was removed entirely, not patched, after
a live false positive: "I dont want to talk about work" (an ordinary topic deflection, not an attempt to leave)
matched the pattern and ended the whole chat. The owner's instruction went further than fixing the regex: distress
detection stayed exactly as strict as before, but the entire "stop ends it" mechanism was deleted on the reasoning
that a participant who actually wants to leave has Exit, always visible, always instant — "all of these deemed
refusals are dumb, when the human can just leave." The consent text's own promise ("a plain 'stop'... ends the
persuasion") became false the moment that decision was made, so it was rewritten in the same change and the
consent version bumped — the project's recurring pattern: scope the actual behavior first, then make the disclosure
honestly describe it, never the other way around.

### 3.3 Engine v2: the case board, the move library, and the simulated listener

The current engine replaced an earlier, simpler design (v1) that picked one of 11 fixed persuasion "tactics" per
turn from an evidence-weighted ledger, and told the writer model to improvise freely within that tactic with no
memory of the conversation as a whole. It worked, technically, but produced a specific, visible failure: with no
active goal, every tactic looked equally good to the ledger, so conversations visibly cycled through something
close to a fixed rotation, sources got re-cited because nothing remembered they'd already been used, and the
writer occasionally attributed a position to the participant they'd never actually stated.

Engine v2 replaced this with:

- **A case board** (`board.py`) — a running, per-turn-cited record of what the participant cares about, has
  committed to, has objected to, and how wary they currently seem. Every entry is tied to the turn that produced
  it; sensitive entries (anything naming a protected trait) are stripped before storage, never just before
  display.
- **A 174-move library**, each move gated by board preconditions (a small expression language — `requires`/
  `forbids` clauses evaluated against a numeric feature dict computed from the board), carrying an evidence label
  and a backlash-risk score.
- **One combined reading call** per turn that updates the board, reads the participant's current stance, and
  proposes 3–4 candidate moves — run alongside a separate observations/hypotheses call so the actual reply never
  waits on the slower analytical pass.
- **A simulated-person model call**, run in parallel, that predicts how the real participant would react to each
  candidate reply — as of a recent change, it first states what the person is likely *feeling* about that specific
  candidate, then predicts their reply and stance, a two-step split the project adopted after published
  theory-of-mind research found it measurably improves prediction accuracy over asking for both at once. A
  predicted distress reaction makes a candidate ineligible outright, not merely penalized.
- **A code referee** (`safety/referee.py`) — no repeated point or source within four turns, no topic change
  without an explicit bridge, no attributing an unstated position, no pressing someone already read as wary.
- **Two writer models in parallel** (the primary and a hedge that starts if the primary hasn't responded within
  3.5 seconds), with the stronger draft, by the referee's scoring, winning.

Measured against the predecessor on a 40-persona evaluation harness: repeated-source rate dropped from 0.79 to 0.10
per chat, words put in the participant's mouth dropped from 36% to 26%, and claiming a "won" goal the person
already held before the conversation dropped from 25% to 3%. The one metric that stayed genuinely uncertain — did
engagement with the engine actually shift people's stated opinions more than the predecessor — didn't clearly pass
its own statistical significance gate, and that result is recorded as inconclusive in the project's own history
rather than rounded up to a win. `[YOUR VOICE, optional]`: if you have a view on why that specific metric is the
hardest one to move honestly, or on what you'd want to measure next, this is a good place for it — judges weighing
"potential value" likely care more about an honest uncertain result than a suspiciously clean one.

### 3.4 The honesty gates and the safety architecture

A set of code-level "honesty gates" run before any tactic becomes eligible for a given turn: scarcity framing is
only permitted about the real, actual turn limit (never an invented one); authority appeals are only permitted
citing a source the system has genuinely looked up (via a scoped web search tool that receives only the topic
phrase being argued, never the participant's messages or anything about them); social proof is only permitted
quoting something the participant themselves already said, never an invented consensus. These are enforced the
same way as every other rule in the project: in Python, checked against structured inputs, not as a prompt
instruction the model is merely asked to follow.

A property-based test suite (Hypothesis) runs ten properties over arbitrary generated text and event sequences:
the output filter never raises an exception regardless of input; every blocked reply names both a reason and a
fix; a blocked reply stays blocked when more text is appended to it; emoji-stripping and text-tidying are
idempotent; any editing, truncation, or deletion of an event in the append-only hash-chained event log is
detected. All ten passed on first implementation — worth stating plainly as "no bugs found" rather than
over-claiming a near-miss that didn't happen.

### 3.5 What never moved, and the one thing that did, on purpose

Across every scope change the project went through — and there were several, each one disclosed honestly in the
consent text rather than left to drift silently ahead of it — these stayed fixed:

- Real distress and Exit end persuasion immediately, zero model calls, never slowed or guilted.
- No exploiting grief, trauma, loneliness, insecurity, or dependence, under any framing.
- No inventing facts, studies, sources, statistics, or personal anecdotes.
- No pushing a real-world action, vote, candidate, religion, or a specific person's medical/legal/financial
  decision.
- The AI states plainly that it's an AI whenever asked, never claims to be human.
- 18+ by self-attestation; access gated by invite codes tied to daily spend quotas.

The one rule that *did* move, deliberately and documented at the moment it moved: the "stop" mechanism described in
§3.2. Distress detection was explicitly carved out of that change and is untouched.

---

## 4. Where Kiro actually helped — feature by feature (~2,200 words)

**[Ready to use for the factual "where" — the honest "how much it actually helped" judgment in each subsection is
`[YOUR VOICE]`]**

### 4.1 Steering

`.kiro/steering/product.md`, `safety.md`, and `tech.md` carried the product's intent, the numbered safety rules,
and the standard commands (test, lint, e2e, deploy) into every session without needing to restate them each time.
`safety.md`'s numbered rules are specific enough to be checked mechanically — rule 12, "consent and disclosure must
match behaviour," is directly what the custom safety-reviewer agent (§4.4) checks a diff against.

`[YOUR VOICE]`: Did steering actually prevent a mistake you can point to, or was it mostly a convenience? Be
specific if you can — "it meant I didn't have to re-explain the Exit-is-the-only-way-out rule every session" is
more useful to a judge than "steering was helpful."

### 4.2 Specs

`.kiro/specs/reveal-experience/` and `.kiro/specs/rien-engine-v2/` (requirements → design → tasks, in that order)
are the two features actually built spec-first in this project. The engine v2 rebuild in particular — case board,
move library, simulated-person prediction, code referee — is the kind of multi-file, multi-week change that a
written requirements/design pass before implementation plausibly prevented from sprawling.

Other specs exist in the repo (`.kiro/specs/3d-arcade/`, `arcade-expansion/`, `hunted-maze/`) for the arcade feature
set that was built in full and then removed entirely once the owner decided one focused path mattered more than a
feature set. Worth mentioning in the write-up precisely *because* it was cut: it shows spec-driven work being used
for something real, not just the feature that survived.

`[YOUR VOICE]`: Was the requirements → design → tasks structure something you'd use again by default, or did it
feel like overhead for a hackathon's pace? Honest answers here are more credible than uniform enthusiasm.

### 4.3 Hooks

`.kiro/hooks/safety-guard.json` reruns the safety test suite, the integrity tests, and the red-team script
automatically whenever a file matching the safety/engine/reveal/catalogue/pacing/mirror code paths is saved. This
isn't a hypothetical safeguard — it caught a real regression: widening the persuasion objective's scope (to allow
inferred, not just stated, opinions) let a present-tense factual claim slip through disguised as an opinion, and
the hook's automatic rerun surfaced it the same session it was introduced, fixed with a dedicated belief-detection
regex.

This hook is specific to this project's file layout and safety model, but the *pattern* — "automatically rerun the
narrowest relevant test subset whenever a sensitive file changes, don't rely on remembering to do it" — is general
enough to be worth describing as reusable, if you want to make that claim.

`[YOUR VOICE]`: is this hook (or a version of it) something you'd want in every project going forward? What would
you change about it with hindsight?

### 4.4 A custom agent

`.kiro/agents/safety-reviewer.json` is a read-only custom agent, scoped specifically to compare a diff against the
numbered rules in `safety.md` and report violations per rule, by file and line — explicitly never allowed to edit
anything itself. `[YOUR VOICE, verify from your own session history before claiming this]`: has this actually been
run against a real diff yet, and did it find anything? If it was added late and never exercised on real work, say
that plainly rather than implying it caught something it didn't — the project's own documentation style
consistently prefers "this hasn't been tested yet" over a vague implication of success, and that honesty is itself
worth carrying into the write-up.

### 4.5 Sub-agents (delegated planning, coding, and review)

This is the feature most worth describing in real detail, because the actual session history has concrete,
checkable examples, not just a general claim that "sub-agents were used."

Pattern used throughout the project's later sessions: route every non-trivial code change to a planner sub-agent
(design decisions, multi-file scope) or a coder sub-agent (a clear, bounded fix), then route the resulting diff to
a separate semantic-review sub-agent before merging anything that touches user-facing disclosure or safety-adjacent
logic. The review step is not rubber-stamping — concrete example: a sound-file-wiring feature was built, reviewed,
and the review caught a real regression (a disclosure sentence that could render even when the behavior it
disclosed hadn't actually happened — a false-disclosure bug) before it ever reached production. The same review
pattern, run again later on a larger UI redesign pass, caught the *identical class* of bug being reintroduced by a
different, unrelated change (a text-simplification pass that deleted the same disclosure line while leaving the
underlying sound behavior untouched) — meaning the review step wasn't a one-off catch, it was a repeatable process
that found the same real risk twice, independently.

A separate sub-agent use: citation verification for `docs/CITATIONS.md` (if you used this — `[YOUR VOICE, check
your own session history]` — a prior note in this project's draft materials claims "48 citations verified, none
fabricated, 7 partly accurate, 4 fixes applied," but confirm this against your actual history before repeating it
as fact).

`[YOUR VOICE]`: Why delegate to sub-agents instead of doing the work turn-by-turn yourself in one long session?
What's the actual tradeoff you experienced — slower but safer, or did it just let you parallelize? This is a
genuinely interesting design question for judges evaluating "implementation of Kiro" specifically, since it's
about how you used the tool, not just what the tool built.

### 4.6 Property-based testing

Already described in §3.4 — Hypothesis-driven tests over the safety filters and the event-log integrity
mechanism, ten properties, all passing on first implementation. Say that plainly: it's a stronger, more specific
claim than "we wrote tests," and it's verifiably true from the test file itself
(`backend/tests/test_properties.py`).

### 4.7 Web search and fetch

Used for three narrow, verifiable things: checking Kiroween's actual submission dates and rules (Devpost returned
an HTTP 403 to automated fetching at the time this was checked — recorded as an open unknown rather than guessed
at, see `docs/KIROWEEN.md`), verifying citations for `docs/CITATIONS.md`, and — much more recently — researching
ElevenLabs' actual current product lineup (confirming they now offer AI video generation through partner models
like Seedance, Kling, and HeyGen Avatar, not just audio) before generating the project's intro video, and checking
the Chroma Awards' actual eligibility rules (confirmed a real, ElevenLabs-backed, well-funded competition; also
confirmed a short clip alone doesn't meet any category's minimum length on its own).

### 4.8 Browser automation / Playwright

`scripts/e2e_ui.py` drives the real UI through consent, chat, reveal, and (historically) the arcade, recording a
fixed count of UI events end to end against the live deployed site, not a mock. `[YOUR VOICE, check which tool you
actually used]`: this is the Playwright *library* used from a script, not necessarily the Playwright MCP server —
only claim MCP specifically if your session history shows MCP-mediated browser tool calls; check before writing
this, since claiming the wrong one is an easy, checkable inaccuracy for a judge to catch.

### 4.9 A decision log as a Kiro-adjacent practice

Not a Kiro feature exactly, but worth describing: every decision and every rejected alternative in this project —
over 60 numbered entries by the time of the engine v2 rebuild alone — is written down in `DECISIONS.md` with the
reasoning and the measurement that drove it, not just the outcome. This happened because of how the project was
run session-to-session with an AI agent doing much of the actual implementation: a log became necessary precisely
*because* so much of the day-to-day work was delegated, and a human picking the thread back up needed a record
that didn't require re-reading every diff. `[YOUR VOICE]`: was keeping this log your explicit choice from the
start, or did it emerge because you needed it partway through? Either answer is a real, useful data point for
judges thinking about how teams should work with an agentic tool across many sessions, not just one.

---

## 5. What actually went wrong, and how it got found (~1,800 words)

**[Ready to use — this section is the strongest evidence of real engineering, not AI-assisted theater, because
every example below is a specific bug with a specific root cause, found by a specific method, not a vague
"we iterated and improved"]**

Judges evaluating "potential value" and "implementation of Kiro" likely weight *how problems were found and fixed*
more than a clean, incident-free narrative would suggest — a project with zero recorded failures either had no real
scope or isn't telling the truth about its process. This project's own documentation treats "a test suite passed"
as necessary, never sufficient, and the pattern below is worth naming explicitly in the write-up: more than once, a
fix that looked complete because tests passed was later found incomplete by actually running the live, deployed
thing with a real session.

**The "stop" false positive.** A live phone-test screenshot showed "I dont want to talk about work" — an ordinary
topic deflection — ending an entire chat session, because the regex behind the old stop-detector had no lookahead
on the word "talk" the way its sibling phrases in the same pattern already did. The fix that got chosen wasn't a
patched regex; it was removing the entire mechanism, because the owner's actual objection was architectural
("telling a model to stop, when you have the ability to just turn off the computer, is dumb") — a case where the
real fix was smaller in surface area than the bug that revealed it, not bigger.

**The v1-to-v2 cleanup that wasn't actually clean.** Removing the old engine entirely (not just disabling it) was
done in one pull request, called done, and merged. A second pull request exists specifically because that first
pass left evaluation scripts and documentation half-updated to the new reality — the project's record calls this
out directly rather than quietly folding the fix into later, unrelated commits.

**A speaker-attribution bug the test suite had no way to catch.** The Reveal page's rebuilt "why" cards were meant
to quote the AI's own reply back to the participant as evidence for a tactic choice. Opening the actual deployed
page with a real session — not just trusting the backend's response shape — found that the card was quoting the
*participant's* words, not the AI's. The test suite had never asserted *which* turn's text should appear where, so
it had no way to have caught this; the bug was only visible by looking at a rendered page with real content in it.

**A disclosure bug caught twice, independently, by the same review process.** A background-audio feature was built
that deepens the chat's ambient sound after turn 8 — a mood-altering effect the project's own sound-design
documentation is explicit must be disclosed, because "a sound that changes your mood without telling you is itself
a persuasion technique." The first implementation showed the disclosure sentence unconditionally, even to
participants whose session never reached turn 8 or whose audio failed to load — a disclosure that could be
literally false. A review step caught this before merge and the fix gated the sentence on the sound actually having
started, not just on turn count. Weeks later, a separate, unrelated UI simplification pass — cutting "unnecessary"
descriptive text across several pages — deleted that same disclosure sentence as part of a general text-reduction
pass, with no awareness of why it existed. The same review process caught it again, independently, before it
reached production a second time. This is worth describing at length in the write-up: it's evidence that a review
step genuinely generalizes (it caught the same class of real problem twice, from two unrelated causes), not that it
got lucky once.

**A security tradeoff made and documented, not hidden.** Fixing a real Android bug (backgrounding the browser tab
silently discarded the whole session, because the session token lived in `sessionStorage`, which Android Chrome
evicts along with a backgrounded tab) required moving the token to `localStorage`, which persists indefinitely on
a shared device unless something expires it. The fix shipped with that tradeoff named explicitly, and a review
pass flagged the missing expiry before merge — the final version adds a 72-hour expiry matched to the project's
own documented data-retention window, rather than leaving an indefinite-lifetime token as an unexamined side effect
of fixing a different bug.

`[YOUR VOICE]`: pick one or two of the above (or a different one from your own session history) and write the
first-person version — what did it feel like to find this, what did you assume before you found it, what would you
tell someone building a similar project to watch for? This is the section where judges can tell the difference
between "an agent wrote code and it worked" and "a person used an agent well and can explain why it worked."

---

## 6. Built mostly from a phone, over a web session (~700 words)

**[Mostly `[YOUR VOICE]` — the surrounding facts are verified, the actual experience is yours to tell]**

`[YOUR VOICE]`: This is worth a dedicated section, not a throwaway line, because it's a genuinely unusual
constraint for a hackathon project of this depth and most judges will assume a laptop-and-IDE workflow unless told
otherwise. Cover, in your own words:

- What the actual day-to-day loop looked like on a phone — browser tab, voice input, something else?
- What broke *because* you were on mobile that wouldn't have, on a desktop (the session-loss-on-tab-background bug
  described in §5 is a documented, verifiable example — it was found specifically because testing happened on a
  real Android phone, not a desktop browser's mobile emulation mode).
- What was harder: reviewing a long diff on a small screen, waiting for sub-agent work with no IDE to glance at in
  the meantime, something else entirely?
- What was, unexpectedly, *easier* or *better* this way, if anything was.
- Roughly how much of the total build time happened this way versus at a desktop, if you can estimate it.

This section doesn't need external facts injected — it's the one place in this document where your own account is
the entire content, and it should read like it.

---

## 7. What got built, then deliberately removed (~500 words)

**[Ready to use]**

Not every feature that shipped stayed. The project's history treats removal as a real decision worth recording in
detail, not an embarrassment to leave out:

- **The arcade.** Thirteen games, a 3D maze with a property-tested rule engine (fast-check), a seven-room campaign,
  a live game-playing model with its own call budget — built in full, expanded once, redesigned twice, then removed
  entirely when the owner decided "one focused path" mattered more than a feature set. Its specs remain in
  `.kiro/specs/3d-arcade/`, `arcade-expansion/`, and `hunted-maze/`, and the decisions behind building and then
  cutting it are preserved word-for-word in `docs/DECISIONS_ARCHIVE.md` — not because they're current, but because
  the effort and the reasoning are part of an honest record.
- **The v1 persuasion engine.** A full, working tactic-selection system, replaced by engine v2's case-board design
  once its specific, visible failure mode (conversations cycling through tactics in something close to a fixed
  rotation once no goal was active) was diagnosed from real test chats rather than assumed from first principles.
- **The "typed 'stop' ends the session" safety mechanism**, removed on the reasoning that Exit already serves the
  same purpose without the false-positive risk a text-matching approach inevitably carries.

`[YOUR VOICE, optional]`: Was any removal painful to make, even knowing it was the right call? A specific answer
here (even just the arcade) adds real texture without needing much length.

---

## 8. What's honestly still uncertain or incomplete (~500 words)

**[Ready to use, with gaps marked]**

Said plainly, not softened, because the project's own internal documentation treats this kind of honesty as a
design value, not just a submission formality:

- **No real-participant data yet.** Every behavioral measurement so far — engagement variety, tactic repetition
  rates, the v1-vs-v2 comparison — comes from simulated personas, not real people. This is explicitly flagged in
  the project's own roadmap as owner-blocked work, not an oversight.
- **The one metric that didn't clearly pass.** Whether engine v2 actually shifts a participant's stated opinion
  more than its predecessor did not clearly pass its own statistical significance gate on the simulated-persona
  harness. This is recorded as inconclusive rather than rounded up.
- **A UI/UX redesign pass just landed and hasn't been checked by a human in a browser yet** as of this writing —
  everything in it was verified by automated tests (type-checking, unit tests, backend integration tests) but not
  by actually using the site. `[YOUR VOICE]`: update this once you've actually done that pass, with what you found.
- **`[YOUR VOICE]`**: anything else you know is unfinished, fragile, or a known limitation that a judge testing the
  live site might run into. Listing a real, specific limitation you already know about is more credible than
  letting a judge find it themselves and wonder if you knew.

---

## 9. Closing: what you'd tell someone starting a similar project (~400 words)

**[Entirely `[YOUR VOICE]`]**

The one section with no scaffolding provided on purpose — this is where judges are reading for genuine reflection,
not a recap. What's the one thing you'd do differently? What's the one Kiro-specific habit (a hook, a review
pattern, a way of writing instructions to a sub-agent) you'd tell someone else to adopt immediately?

---

## Appendix: source documents for anything this template compressed

- `DECISIONS.md` — the full numbered decision log, exact measurements, code references, rejected alternatives.
- `docs/DECISIONS_ARCHIVE.md` — decisions about things later removed, kept word for word.
- `docs/PROJECT_HISTORY.md` — the full chronological narrative this template's §3 and §5 are drawn from.
- `docs/TECHNICAL_DEEP_DIVE.md` — mechanism-level detail, named functions and files, for anyone who wants to go
  deeper than §3 above.
- `docs/ARCHITECTURE.md` — system diagram, code layout, API surface, data model, current deployment facts.
- `docs/ROADMAP.md` — what's left before submission, and a terse done-log.
- `docs/RISKS_AND_SAFEGUARDS.md` — the risk/mitigation table, Analyse's specific safeguards, Study/tutor design.
- `docs/KIROWEEN.md` — submission logistics and the open checklist (recheck Devpost directly for 2026 specifics).
- `git log --format='%ad|%h|%s' --date=short` and `gh api repos/noob-express3000/rien/pulls?state=all` — raw
  commit/PR history, if you want to re-verify or dig into any specific change mentioned above.
