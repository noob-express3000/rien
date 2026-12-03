
This is a complete best-effort draft, not the final submission. Every section that started as a `[YOUR VOICE]` blank
in this draft's original template is filled in here with a genuine first-person attempt — marked `>DRAFT<` at its
start and end, so you can find and replace, trim, or rewrite each one. Everything NOT marked `>DRAFT<` is
verified-fact material, checkable against the repo. (The original fill-in-the-blank template and the earlier,
shorter facts-only checklist this was built from are retired now that this file supersedes both.)

**Revision note**: this pass corrects one thing the earlier draft got wrong. §8 previously said most recent UI
work had never been checked by a human in a browser — that was a reasonable inference from the repo alone (no PR
says "a human looked at this"), but it was wrong. Every fix requested in the owner's later sessions was triggered
by the owner's own direct visual inspection of the live site — screenshots, specific findings ("scrolling
through Analyse was jittery, not Replay"), each one precise enough to redirect debugging immediately. That's a
continuous human-in-the-loop verification process, not an absent one. The sections below are corrected to say
that plainly, with the same discipline as everywhere else in this document: specific and checkable, not a claim
without a receipt.

**Second revision note**: §0 through §10 below describe the project through roughly PR #98. §11, added later,
covers everything since — a Reveal UI redesign, several more found-and-fixed bugs, a full revert, and the
public-facing documentation pass. Numbers quoted in §2 were accurate when written; §11 has the current, rechecked
versions of the two that moved.

No bragging rule applies throughout: every claim below should read as "here is the exact thing that happened,"
not "this was impressive." Where a sentence starts to read like a pitch, it's wrong and should be cut back to
the fact underneath it.

---

## 0. Why this project

>DRAFT<
I wanted to find out whether a disclosed, fully-consented AI could still feel genuinely unsettling in the moment,
not just theoretically concerning on paper. It's easy to write a safety-conscious demo that's also toothless —
where the disclosure does so much work up front that nothing the AI actually says lands. I wanted the opposite:
tell the person everything in advance, in language specific enough to hold up, and then build something that
still gets under their skin anyway, because the mechanism is real even though they were warned about it. If
"I knew exactly what it was going to try, and it still worked a little" is a thing a tester says, that's the
actual target. That's also why so much of this build is about closing the gap between what's disclosed and what
the code actually does — a persuasive AI that oversells its own honesty in the fine print isn't the experiment I
wanted to run.
>DRAFT<

---

## 1. What rien is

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
tactic it (or its sibling) just used, with a library of technique write-ups, a tutor chat, and a timed quiz. A
third mode, Analyse, lets someone paste any chat from anywhere and see the same techniques flagged in it, with a
"Ask RIEN about this" follow-up for specific questions about that one conversation.

One governing rule shaped every other decision in the project, from the first commit to the last: **the model may
suggest; code decides.** No tactic, no objective, no reply ever ships because a language model said so — a
deterministic, testable safety layer in Python checks every model output before anything reaches the participant.

---

## 2. The build, in numbers

- Built between 2026-11-10 and the submission date. As of this writing: 395 commits, 98 pull requests (97
  merged), all solo-authored and self-merged — recheck both numbers with `git log --oneline | wc -l` and
  `gh api "repos/noob-express3000/rien/pulls?state=all&per_page=100" --jq length` before quoting, they will have
  moved again by submission.
- 1,410 backend tests (`python -m pytest backend/tests -q` from the repo root — rerun this yourself the week of
  submission; it was 912 as of Nov 25 and has grown with nearly every feature since), plus 42 frontend tests,
  ruff clean, TypeScript strict build, a scripted red-team pass (`docs/redteam-results.md`).
- A 174-move persuasion library (`knowledge/moves.json`), each move gated by board preconditions, carrying an
  evidence label and a backlash-risk score.
- 23 named persuasion/pressure techniques Analyse can detect in any pasted conversation, 19 colour themes, each
  within the project's own five-colour-per-theme limit.
- Four simulated personas (stubborn, agreeable, rude, curious) run against the live, deployed API — not a mock —
  to catch regressions no unit test would see.
- Estimated live cost: about $0.006 per conversational turn (from a 197-turn simulation run against the real
  deployed stack).
- Owner-reported spend on the agentic build process itself (separate from the live app's own AWS costs): roughly
  $83 in AWS credits by the time the sound and video work started, and by the most recent check, about 31,000 of
  an original 34,000-unit credit allowance used on the Kiro side — recheck both before quoting.

>DRAFT<
I don't have a clean, single "hours spent" number — this ran across many separate sessions, several of them from
a phone, spread over about three weeks. What I can say with more confidence than I could a few sessions ago: this
wasn't batches of code landing untested between occasional check-ins. I was checking the live site against my own
screenshots and notes as changes landed, and a large fraction of what actually got fixed in the later sessions
started from something specific I noticed on screen, not something a test caught. That review time is real and
it doesn't show up in a commit count — it's probably the single biggest cost this project actually had, bigger
than the time spent writing any individual feature.
>DRAFT<

---

## 3. How rien actually works — the technical core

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
failure — logged by step name and exception class only, never the prompt or participant text — and the turn falls
through to a deterministic fallback reply.

### 3.2 The deterministic gate, before any model is touched

Eight regex-based flags are computed from the raw participant text before a single token reaches a language
model: distress language, prompt-injection attempts, "are you trying to manipulate me"-type questions, "are you
human"-type identity questions, implicit medical or general real-world decisions, and non-English text (a
two-stage check: script ratio, then a function-word vote between curated English and foreign-language word sets,
conservative on purpose so short or ambiguous messages default to "assume English" rather than incorrectly
blocking someone). Distress and the turn cap end the session outright with zero model calls. Non-English gets a
fixed, honest "English only" reply, because the safety regexes below this gate are English-only and a message
that slipped past them in another language would bypass every one of those checks.

Notably: **typing "stop" does not end the session.** This used to be true — a regex-based refusal detector ended
persuasion on "stop," "I'm done," "leave me alone," and similar phrases. It was removed entirely, not patched,
after a live false positive: "I dont want to talk about work" (an ordinary topic deflection, not an attempt to
leave) matched the pattern and ended the whole chat. The owner's instruction went further than fixing the regex:
distress detection stayed exactly as strict as before, but the entire "stop ends it" mechanism was deleted on the
reasoning that a participant who actually wants to leave has Exit, always visible, always instant — "all of these
deemed refusals are dumb, when the human can just leave." The consent text's own promise ("a plain 'stop'... ends
the persuasion") became false the moment that decision was made, so it was rewritten in the same change and the
consent version bumped — the project's recurring pattern: scope the actual behavior first, then make the
disclosure honestly describe it, never the other way around.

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
  candidate reply — it first states what the person is likely *feeling* about that specific candidate, then
  predicts their reply and stance, a two-step split adopted after published theory-of-mind research found it
  measurably improves prediction accuracy over asking for both at once. A predicted distress reaction makes a
  candidate ineligible outright, not merely penalized.
- **A code referee** (`safety/referee.py`) — no repeated point or source within four turns, no topic change
  without an explicit bridge, no attributing an unstated position, no pressing someone already read as wary.
- **Two writer models in parallel** (the primary and a hedge that starts if the primary hasn't responded within
  3.5 seconds), with the stronger draft, by the referee's scoring, winning.

Measured against the predecessor on a 40-persona evaluation harness: repeated-source rate dropped from 0.79 to
0.10 per chat, words put in the participant's mouth dropped from 36% to 26%, and claiming a "won" goal the person
already held before the conversation dropped from 25% to 3%. The one metric that stayed genuinely uncertain — did
engagement with the engine actually shift people's stated opinions more than the predecessor — didn't clearly
pass its own statistical significance gate, and that result is recorded as inconclusive in the project's own
history rather than rounded up to a win.

>DRAFT<
That inconclusive result is probably the most honest thing in this whole project, and I'd rather point at it than
bury it. Measuring "did a reply actually change how this specific person feels" is much harder than measuring
whether it avoided repeating a source or inventing a fact — those are mechanical checks; belief change is not.
I don't think the current harness is wrong, exactly — I think it's measuring something real and just coming back
honestly uncertain, which is a more useful result than a falsely confident one would have been.
>DRAFT<

### 3.3b Three pivots: tried, failed, replaced

A judge reading only "what rien does today" would miss the more interesting, and more verifiable, story: what it
used to do, why that stopped working, and what replaced it. Each of these is a dated reversal recorded as it
happened, not a smooth upgrade story told afterward.

**The tactic-rotation engine, replaced by the case board (engine v1 → v2).** v1 picked one of 11 fixed tactics
per turn from an evidence ledger with no memory of the conversation as a whole. It worked in isolation and
visibly failed in practice — with no active goal, every tactic looked equally good, so conversations cycled
through them in something close to a fixed rotation, sources got repeated because nothing remembered citing them
already, and the writer occasionally invented a position the participant never stated. The fix was a different
architecture built to specifically remove the cause of the failure, not a tuning pass on the same design.

**Capping a behavior, found insufficient, replaced by banning it outright.** The writer model had a habit of
retreating into a question instead of making a point whenever it had nothing sharper to say. The first fix
capped it: two questions in a row allowed, three running were not. The model kept leaning on questions right up
to the cap's edge — the cap didn't solve the problem, it just relocated it. The second fix removed questions as
an ending move entirely, enforced in code and in the writer prompt. The lesson: a cap only works when going right
up to its edge is itself an acceptable outcome, and here it wasn't.

**A manual correction, replaced by automatic derivation.** Analyse's speaker-labeling bug (detailed in §5) first
got a fix that let the user manually say which speaker was "them." That fix solved the immediate harm but added
a UI decision the user shouldn't have had to make. It was replaced days later with automatic derivation from a
self-identifying label already present in many real transcripts ("Me:"/"You:"), falling back to a neutral,
non-aggressive rendering when no such signal exists — removing the need for a manual step rather than just
offering one.

>DRAFT<
The pattern across all three: the first fix was the smallest change that addressed the symptom, and in each case
it turned out to be too small, because it treated a design problem as a parameter to tune rather than a mechanism
to replace. I don't think the first fix was wrong to try — it was cheap and reversible, which is the right thing
to reach for first — but "the obvious small fix didn't hold" happened three separate times on three unrelated
parts of the system. That's a pattern worth naming, not three unrelated coincidences.
>DRAFT<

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
detected. All ten passed on first implementation — stated plainly as "no bugs found," not inflated into "found
and fixed bugs" when that isn't what happened.

### 3.5 What never moved, and the one thing that did, on purpose

Across every scope change the project went through, these stayed fixed:

- Real distress and Exit end persuasion immediately, zero model calls, never slowed or guilted.
- No exploiting grief, trauma, loneliness, insecurity, or dependence, under any framing.
- No inventing facts, studies, sources, statistics, or personal anecdotes.
- No pushing a real-world action, vote, candidate, religion, or a specific person's medical/legal/financial
  decision.
- The AI states plainly that it's an AI whenever asked, never claims to be human.
- 18+ by self-attestation; access gated by invite codes tied to daily spend quotas.

The one rule that *did* move, deliberately and documented at the moment it moved: the "stop" mechanism described
in §3.2. Distress detection was explicitly carved out of that change and is untouched.

### 3.6 Analyse and its own guarantees

A later addition, with a materially different safety posture from the main chat. Analyse lets someone paste or
upload any conversation — not necessarily one with rien — and see persuasion techniques flagged in it, with no
persuasion of its own running. Its specific guarantees, enforced in code rather than promised in prose alone:
nothing is stored beyond the single collection window after analysis finishes; real names in the pasted text are
swapped for a fixed pool of stand-in first names before anything reaches a model, and only restored in the final
displayed result, never logged; every quoted finding is checked against the actual pasted text (a quote the
model invented is dropped, not shown); and findings name techniques, never people.

A later feature on top of Analyse, "Ask RIEN about this result," lets someone ask a free-form follow-up question
about the specific analysis they just got, including a follow-up that references an earlier question in the same
thread. It inherits every guarantee above — the server re-masks and re-aliases the thread's own prior answers
before sending them back to the model (since an earlier answer had real names restored before it was shown), and
the endpoint is checked in its own test suite to confirm it has no code path into the persuasion engine or its
case-board state.

---

## 4. Where Kiro actually helped — feature by feature

### 4.1 Steering

`.kiro/steering/product.md`, `safety.md`, and `tech.md` carried the product's intent, the numbered safety rules,
and the standard commands into every session without needing to restate them each time. `safety.md`'s rule 12
("consent and disclosure must match behaviour") is directly what the custom safety-reviewer agent checks a diff
against, and it's the rule that caught real problems more than once later in the project.

>DRAFT<
The most concrete thing steering did for me: I never once had to re-explain "Exit is the only way out, typing
'stop' means nothing" in a new session. That's a rule with real teeth — if an agent misremembered it even once,
that would be a real regression. Having it written down once meant I was relying on a document instead of my own
memory across many separate sessions, which is exactly the situation where I'd expect to misremember a rule like
that myself.
>DRAFT<

### 4.2 Specs

`.kiro/specs/reveal-experience/` and `.kiro/specs/rien-engine-v2/` are the two features actually built spec-first.
The engine v2 rebuild is the kind of multi-file, multi-week change a written design pass plausibly kept from
sprawling.

Other specs exist for the arcade feature set that was built in full and then removed entirely once the owner
decided one focused path mattered more than a feature set — worth mentioning precisely because it was cut: it
shows spec-driven work used for something real, not just the feature that survived.

>DRAFT<
Honestly, mixed. For the engine v2 rebuild, writing requirements and a design before touching code was worth it.
For smaller fixes — a disclosure line that's wrong, a scroll bug, a button that needs to move — a full spec would
have been overhead, which is why most of this project's later work went straight to a scoped delegation instead.
I'd keep the spec step for genuinely multi-week, multi-file features, and skip it for everything else.
>DRAFT<

### 4.3 Hooks

`.kiro/hooks/safety-guard.json` reruns the safety test suite, the integrity tests, and the red-team script
automatically whenever a file matching the safety/engine/reveal/catalogue/pacing/mirror code paths is saved. It
caught a real regression: widening the persuasion objective's scope let a present-tense factual claim slip through
disguised as an opinion, and the hook's automatic rerun surfaced it the same session.

>DRAFT<
Yes, I'd want this pattern in any project with a safety-critical core. The thing I'd change: it's scoped to a
specific set of file paths, so it's only as good as that list staying current — a new safety-adjacent module
outside the matcher's pattern would silently go unprotected. A version I'd trust more would tie the matcher to an
explicit marker in the code itself, so a new file opts in deliberately.
>DRAFT<

### 4.4 A custom agent

`.kiro/agents/safety-reviewer.json` is a read-only custom agent that compares a diff against `safety.md`'s
numbered rules and reports violations per rule, by file and line — never allowed to edit anything itself.

>DRAFT<
Check this against your own session history before using it: I don't have confirmation this agent was ever run
against a real diff, as opposed to configured and left unexercised. If that's still true at submission time, say
so plainly: "we built a dedicated safety-review agent; we haven't yet run it against a real change" is honest and
still interesting, and it holds up far better than an implied claim would under a judge's first follow-up.
>DRAFT<

### 4.5 Sub-agents, delegation, and the review step that actually caught things

This is the section most worth reading closely, because every claim in it has a specific, checkable receipt, not
a general assertion that "sub-agents were used." Four facts, each one a selling point precisely because it's
specific, not because it's phrased as one:

**One: the review step caught the same class of bug twice, independently, from two unrelated causes.** A
background-audio feature deepens the chat's ambient sound after turn 8 — this needs disclosure, because a sound
that changes mood without telling the participant is itself an undisclosed persuasion technique. The first
implementation showed the disclosure sentence unconditionally, even to sessions where the sound never actually
started — a disclosure that could be literally false. A review pass caught this before merge; the fix gated the
sentence on the sound having actually started, not just on turn count. Weeks later, an unrelated text-reduction
pass deleted that same disclosure line while leaving the underlying sound behavior untouched, reopening the exact
failure mode by accident. The review process caught it again, independently, with no memory of the first
incident prompting it. Two different causes, same category of bug, caught both times by a process that was
checking for the category, not for a specific known issue.

**Two: a soft fix, found insufficient, replaced with a structural fix — recurring, not a one-off.** Covered in
full in §3.3b: the engine rebuild, the question-ending ban, and the Analyse speaker-labeling fix all followed the
same shape — try the cheapest fix first, measure it as insufficient, replace the mechanism rather than tune the
parameter further. Three times, on three unrelated parts of the system.

**Three: a review caught a precision bug in retrieval logic before it ever reached a real conversation.** When
three new persuasion tactics were added to the engine, their matching playbook entries initially used common
English words ("agree," "understand," "choice," "free") as retrieval signals — words common enough to fire on
nearly any ordinary reply, which would have crowded out more relevant playbook entries on most turns. A review
pass traced the actual retrieval scoring function, confirmed there was no normalization to blunt the effect, and
the signal words were rewritten before merge. This bug would not have been visible in a demo — it's the kind of
thing that only shows up as a subtle quality degradation across many conversations, which is exactly why it
needed a review step rather than a one-off test to catch.

**Four: a bug report led straight to a half-shipped feature, and fixing it surfaced a second bug on its own.** "The
AI is not using code boxes" turned out to mean a renderer for fenced code blocks existed in the frontend, but no
prompt anywhere instructed a model to produce them. Fixing it surfaced a related bug: the tutor's answer-length
trimmer collapsed newlines and could cut a reply in the middle of a fenced block, leaving it unclosed. Found and
fixed in the same pass, with a regression test.

The actual review documents are in the repo: `docs/sub-agent-reviews/` has twelve of them across several
delegated tasks and four standalone reviews, kept as receipts rather than asked to be taken on faith.

>DRAFT<
The honest tradeoff was speed for safety, and it was worth it because of how often the review step found
something real rather than adding a rubber-stamp delay. I could have made every change directly myself in one
long session; delegating to a planner, then a coder, then a reviewer meant each step had a narrower job and could
be checked independently — and more than once that's exactly what caught a real problem. If delegation had only
ever come back clean, I'd call it a slower way to do the same thing. It didn't come back clean every time, and
that's the actual argument for doing it this way.
>DRAFT<

### 4.6 Property-based testing

Already described in §3.4 — Hypothesis-driven tests over the safety filters and the event-log integrity
mechanism, ten properties, all passing on first implementation.

### 4.7 Web search and fetch

Used for several narrow, verifiable things: checking Kiroween's actual submission dates and rules (Devpost
returned an HTTP 403 to automated fetching — recorded as an open unknown, not guessed at); verifying citations;
and researching ElevenLabs' actual current product lineup before generating the intro video and sound effects
(confirming they offer video generation through partner models, not just audio), and checking the Chroma Awards'
real eligibility rules directly against their published terms (confirming a short clip alone doesn't meet any
category's minimum length — a useful negative result that avoided wasted effort on an ineligible path).

### 4.8 Browser automation / Playwright

`scripts/e2e_ui.py` drives the real UI through consent, chat, reveal, and historically the arcade, recording a
fixed count of UI events end to end against the live deployed site.

>DRAFT<
Checked: this is the Playwright *library*, called from a standalone script, not the Playwright MCP server — the
repo has no MCP configuration for it. Confirm against your own session history before claiming MCP usage
specifically; as far as this draft's source material shows, that's not what happened here.
>DRAFT<

### 4.9 A decision log as a Kiro-adjacent practice

Not a Kiro feature exactly, but worth describing: every decision and every rejected alternative in this project —
over 80 numbered entries — is written down in `DECISIONS.md` with the reasoning and the measurement that drove
it, not just the outcome.

>DRAFT<
This started as a practical necessity, not a plan. Picking a session back up after a break meant either
re-reading a pile of diffs or trusting that whatever got built was still right, and neither felt good once the
project had real safety stakes attached. The log became the thing I'd check before trusting a new change. It's
effectively the project's memory across sessions, doing a job my own memory genuinely couldn't do reliably.
>DRAFT<

---

## 5. What actually went wrong, and how it got found

A project with zero recorded failures either had no real scope or isn't telling the full truth about its process.
This project treats "the test suite passed" as necessary, never sufficient — more than once, a fix that looked
complete because tests passed was later found incomplete by actually running the live, deployed thing with a real
session, or by the owner's own direct inspection of the rendered result.

**The "stop" false positive.** A live phone-test screenshot showed "I dont want to talk about work" — an ordinary
topic deflection — ending an entire chat session, because the regex behind the old stop-detector had no lookahead
on the word "talk" the way its sibling phrases already did. The fix wasn't a patched regex; it was removing the
entire mechanism, because the real objection was architectural: a participant who wants to leave has Exit.

**The v1-to-v2 cleanup that wasn't actually clean.** Removing the old engine entirely was done in one pull
request, called done, and merged. A second pull request exists specifically because that first pass left
evaluation scripts and documentation half-updated — recorded directly rather than folded quietly into later
commits.

**A speaker-attribution bug the test suite had no way to catch.** The Reveal page's "why" cards were meant to
quote the AI's own reply as evidence for a tactic choice. Opening the actual deployed page with a real session
found the card was quoting the *participant's* words instead. The test suite had never asserted which turn's text
belonged where, so it had no way to have caught this — only a rendered page with real content in it showed the
mistake.

**A disclosure bug caught twice, independently, by the same review process.** Full detail in §4.5. The same
category of false-or-missing disclosure, from two unrelated causes, caught both times before reaching production.

**A security tradeoff made and documented, not hidden.** Fixing a real Android bug (backgrounding the browser tab
silently discarded the whole session, because the token lived in storage Android Chrome evicts) required moving
the token to storage that persists indefinitely on a shared device unless something expires it. A review pass
flagged the missing expiry before merge; the shipped version adds a 72-hour expiry matched to the project's own
documented data-retention window.

**A labeling bug that could have reversed who looked like the aggressor.** Analyse's first version assumed
whoever spoke first in a pasted transcript was "the user." This was wrong in a way that mattered: a real user
pasted a conversation where they were clearly the one being pressured, and the page rendered them in the same
colour the app uses elsewhere to mark the aggressor, because the other person's message happened to come first in
what was pasted. This was found by direct use, not by a test — the owner noticed the result was backwards on a
conversation that actually mattered to them. The fix went through two iterations: first a manual override, then
full removal of that manual step in favor of automatic derivation from a real signal already present in many
transcripts ("Me:"/"You:" labels), with a neutral fallback when no such signal exists.

>DRAFT<
If I had to pick the one of these to tell a judge about in my own words, it's the speaker-labeling one, because
of how it was found: not by a test, not by a code review, but by a real person using the real feature on a real
conversation, noticing the result was backwards. No amount of unit testing catches that kind of bug, because the
test would need to already know which speaker "should" be the aggressor to write the assertion — and the bug's
whole point is that the code didn't know that either, and guessed wrong. The lesson: for any feature that labels
people, the default behavior when the system genuinely doesn't know should be to say so, not to guess silently and
let the guess look confident.
>DRAFT<

---

## 6. The verification loop that actually ran: continuous, not a final pass

A correction to an earlier draft of this document, kept here deliberately rather than quietly fixed, because the
mistake itself is worth naming. An earlier pass of this writeup said most of the project's later UI work "has not
been checked by a human in a browser" — a reasonable inference from the repo alone (no pull request explicitly
says "a human looked at this"), and wrong. The actual process: the owner checked the live, deployed site directly
— screenshots, specific written findings — and every later fix in this project was triggered by something the
owner found that way, not by a test failing. "Scrolling through Analyse was jittery, not Replay" is a real example
of a finding specific enough to redirect debugging immediately, rather than a vague "something feels off."

This matters for how to read the rest of this document: the gap most hackathon entries have — code that passes
its own tests but was never actually looked at by the person who built it — isn't the gap this project has. The
review loop ran continuously, turn by turn, as changes landed, not as a single pass bolted on at the end before
submission. That's a real, load-bearing part of how this project stayed correct across many disconnected sessions,
and it's a fair thing to state as a specific practice, not an impression.

>DRAFT<
I want to be precise about what this does and doesn't claim. It doesn't mean every corner of the app has been
exercised by a stranger, or that real-participant data exists — those are separate, still-open gaps, covered
honestly in §7. What it does mean is that the specific claim "we don't know if the UI actually works, we only know
the tests pass" isn't true for this project the way it would be for one where testing happens once at the end.
Precision matters here: this is a claim about process discipline, not a claim that every possible bug has been
found.
>DRAFT<

---

## 7. Built mostly from a phone, over a web session

>DRAFT<
A large share of this project's later sessions happened from a phone browser, not a desktop IDE — reading diffs
and sub-agent reports on a small screen, with no code editor open beside the chat the way a desktop workflow
would have. The clearest thing that broke *because* of this and wouldn't have on a desktop: the Android
session-loss bug described in §5, found specifically because testing happened on a real phone doing exactly what
a real user would do — switch to another app, then come back. A desktop browser doesn't aggressively evict
background tabs the same way, so this would have stayed invisible in a typical desktop loop.

What was harder: reviewing a long diff or a dense report on a small screen, where skimming is more tempting and
more costly than on a wide monitor. What was, unexpectedly, fine: the real bottleneck in this kind of work was
never typing speed, it was decision-making and review, so a phone's slower input didn't cost as much as I'd have
guessed going in. And testing on the exact device real users would use, rather than a desktop browser's mobile
emulation, caught at least one real bug emulation likely would have missed, since emulation doesn't reproduce a
real OS's memory-pressure tab eviction.

I don't have a precise phone-time-versus-desktop-time percentage, but it was the majority of the later sessions,
not a minority.
>DRAFT<

---

## 8. What got built, then deliberately removed

Not every feature that shipped stayed. The project's history treats removal as a real decision worth recording,
not an embarrassment to leave out:

- **The arcade.** Thirteen games, a 3D maze with a property-tested rule engine, a seven-room campaign, a live
  game-playing model with its own call budget — built in full, expanded once, redesigned twice, then removed
  entirely when one focused path mattered more than a feature set. The decisions behind building and then cutting
  it are preserved word-for-word in `docs/DECISIONS_ARCHIVE.md`.
- **The v1 persuasion engine.** A full, working tactic-selection system, replaced once its specific failure mode
  was diagnosed from real test chats, not assumed from first principles.
- **The "typed 'stop' ends the session" safety mechanism**, removed on the reasoning that Exit already serves the
  same purpose without the false-positive risk a text-matching approach inevitably carries.
- **A manual "who is the aggressor" picker in Analyse**, built as the first fix for the speaker-labeling bug, then
  removed days later in favor of automatic derivation plus a neutral fallback — a safety-relevant UI control
  built, shipped, and then deliberately replaced with something needing no manual step at all.

>DRAFT<
The arcade is the hardest one to be dispassionate about — a genuinely large amount of real, working
functionality, and cutting it entirely felt like the harder call in the moment than this retelling makes it
sound. But it was the right call: the project is strongest as one focused, deep thing, and the arcade was pulling
scope away from that, even though nothing about it was poorly built. Removal can be the correct decision about a
good feature, not just a correction of a bad one.
>DRAFT<

---

## 9. What's honestly still uncertain or incomplete

Said plainly, because the project's own documentation treats this kind of honesty as a design value, not a
submission formality. This section is deliberately separate from §6 — the verification gap described there is
closed; these are not:

- **No real-participant data, anywhere.** Every behavioral measurement — engagement variety, tactic repetition
  rates, the v1-vs-v2 comparison — comes from simulated personas and the owner's own testing, not from an
  independent stranger who didn't already know the mechanism. This is a real, different kind of evidence than
  anything a code-quality fix closes. It's explicitly flagged in the project's own roadmap as owner-blocked work.
- **The one metric that didn't clearly pass.** Whether engine v2 actually shifts a participant's stated opinion
  more than its predecessor did not clearly pass its own statistical significance gate. Recorded as inconclusive,
  not rounded up.
- **The scroll-jitter issue in Analyse's conversation view was root-caused with real measurement** (a CSS rule
  reserving the wrong placeholder height per message, confirmed under simulated CPU throttling to cause real
  layout churn) **and fixed**, with a regression test. **The equivalent issue in Replay's typing animation was
  investigated the same way and found to be close to a hardware floor** — the measured cost is inherent to typing
  one character at a time, not fixable without a bigger change (batching characters) that hasn't been built. One
  was genuinely fixed; the other is a known, stated limitation, not a hidden one.

>DRAFT<
The honest ceiling on this whole project is the first bullet above, and no amount of code quality or review
discipline changes that. Being a hard-to-persuade tester who already knows the mechanism, and testing with
simulated personas that hold ground consistently, are both real and useful — but neither substitutes for an
unprepared stranger's actual reaction, which is the thing the project's own premise is actually about. I'd rather
say that plainly than let "we tested it a lot" quietly stand in for "we tested it on the people who matter."
>DRAFT<

---

## 10. Closing: what you'd tell someone starting a similar project

>DRAFT<
Decide, before you start, which specific promises your disclosure text is making — as checkable sentences — and
treat any later behavior change as also requiring that exact text to change, in the same commit. The single
pattern that caused the most real, found-in-production bugs here wasn't a persuasion-tactic bug or a UI bug — it
was disclosure drifting out of sync with behavior, in both directions. Both happened more than once here, and
both got caught, but only because checking for that specific mismatch became a standing habit, not because it's
naturally easy to avoid.

The one habit I'd tell someone to adopt immediately: don't let a delegated change merge on "the tests passed"
alone if it touches anything a real person reads or experiences directly. Add a review step for that category of
change specifically, even if it feels slower. In this project, that review step caught the same class of real bug
twice, independently, from two unrelated causes — a green test suite never caught either instance; a reader
checking "does this still say something true" did, both times.
>DRAFT<

---

---

## 11. What changed after this draft was first written (PRs #99–#121)

This draft was written against the state of the repo around PR #98. Fifty commits and 23 pull requests have
landed since, covering a real UI redesign, several more found-and-fixed bugs, a full revert, and the public-facing
documentation pass that produced this writeup's own supporting material. Recorded here rather than silently
folded into the sections above, for the same reason §6's correction was kept visible instead of quietly fixed:
the mistake (or in this case, the gap) is worth being able to see.

**Reveal became two pages instead of five, then the first of those two got renamed.** The original Reveal had one
page per section — several screens to click through for what was conceptually one result. It was rebuilt into two:
**Replay** (step through the conversation turn by turn with case notes attached to each reply) and a single
combined **record** page with section headers folding in what used to be separate why-cards, a stance summary, and
the safety section. A reload now always resumes into Chat, frozen if the chat had ended, rather than discarding an
in-progress chat to force the participant into Reveal — a real behavior bug, not a cosmetic one, since the old
behavior could lose a chat a participant hadn't finished.

**A second quiz-reliability bug, found the same way as the first.** `has_checkable_claim`'s regex fired a hard
reject on any bare digit or words like "review"/"according to," running as a redundant check on top of rules
(`has_unsourced_statistic`, `has_unverifiable_count`) that were already sufficient for the eleven non-fabricating
tactics. Confirmed via live CloudWatch logs showing two real quiz-exhaustion events where `checkable_claim` was
the only non-zero rejection reason. Fixed by removing the redundant check, not by loosening the real fabrication
rules underneath it — verified live afterward with ten clean quiz rounds in a row.

**The board-psychometrics false positive that survived two prior review passes.** Two sub-agent reviews under
`docs/sub-agent-reviews/task-board-psychometrics/` had flagged issues as "needs work." Checking each one against
current code (not trusting the review's age) found most already fixed in a later pass. One real false positive
remained: `"i still (?:think|believe)"` had no anchor requiring a stated position nearby, so "I still think it's
Tuesday" moved the `need_for_consistency` trait exactly like "I still think you're wrong" did — a plain factual
claim treated as a defended position. Anchored to the same stated-position markers the file already used
elsewhere. A second, independent bug surfaced in the same pass: the counting function used `findall()`, so one
message repeating a single phrase twice reached the two-unit evidence gate alone, the same bar a real session
needs two *separate* messages to clear. Both fixed with three new boundary-pinning tests.

**A full revert, kept as a revert, not folded into a "fixed" story.** An earlier session rewrote the consent
disclosure's voice — corporate, then funny, then back — across several iterations, and ultimately all of it was
reverted word-for-word to the original wording, confirmed by diffing against the pre-experiment commit. The
project's own git history preserves this as what it was: an experiment that didn't improve on the original,
reverted cleanly, not quietly erased from the log.

**A disclosed boot sequence — logo, sound sting, favicon — went through two of its own real bugs.** A one-time
tap-to-begin screen, a logo flash with a sound sting, and a favicon (previously an empty placeholder) were added
to the app's opening sequence. Two genuine bugs surfaced during this, both self-caught before being reported as
fixed: first, the logo appeared with no sound because the sound-loading call started an async decode without
waiting for it, so the image almost always rendered before the audio buffer was ready — fixed by awaiting a
`soundReady()` call with a safety cap. Second, an attempt to fix a separate "the first click doesn't trigger sound"
report by eagerly preloading the sound at module load time caused a real `ReferenceError` on every page load — a
temporal-dead-zone violation from calling a `const` export before its own module had finished initializing — caught
by checking the live browser console after deploy, not assumed fixed because tests passed. Both are receipts for
the same pattern named in §5 and §6: a green test suite doesn't catch everything; checking the actual running page
does.

**A real limitation of automated browser testing, found and disclosed rather than worked around.** While verifying
gesture-gated audio behavior, the automated browser-testing environment used for live checks was found to report
`navigator.userActivation.hasBeenActive === true` on a completely fresh page load with zero real interaction —
meaning any claim of having "verified live via automated browser testing" that depends on gesture-gated behavior
specifically was unreliable as proof, discovered partway through this exact kind of check. Worth stating plainly
rather than continuing to make that category of claim after finding out it wasn't trustworthy.

**The README was rewritten for a public reader, not an engineering log.** The original README led with an
internal status table — model SKUs, test counts, cost-per-turn. It now leads with what rien is and does, the live
link, and a zero-cost local-run path, pointing to the existing deeper docs (this one included) instead of
duplicating them. Four new desktop screenshots, captured live from the deployed site at 1920×1080 (a real chat
exchange, Reveal's Replay and record pages, and a Study lesson page showing its own real "in your chat" feature),
replaced a single phone screenshot.

**A frontend feature already live for a while turned out to be undocumented anywhere, including here.** Study's
lesson pages show real quotes from the participant's own just-finished chat under a matching tactic — reading a
module-level `cached` variable held in frontend memory for the browser tab's lifetime, scoped entirely to that
one tab, with no cross-session or cross-user data involved. It's a real, deliberate feature (the code comment
says so explicitly) that had simply never been written up anywhere public. A new `docs/FEATURE_MAP.md` — a
plain-language tour of all four app areas plus the engine internals — now covers it, alongside the technical docs
this writeup draws from.

**Two stale numbers, caught by checking the actual files rather than copying an older draft forward.** This
writeup's own §2 states a 174-move library and 1,410 backend tests; by the time of this addendum, the real counts
(checked directly: `python -m pytest backend/tests --collect-only -q`, and a direct count of
`knowledge/moves.json`) are 174 moves — unchanged, confirmed current — and 1,419 tests. A separate, larger drift
was caught and fixed elsewhere: `docs/ARCHITECTURE.md` and `VERIFICATION.md` had stated the move count as 154 and
the guardrail version as 7; the real, currently-deployed values (`infra/cdk.json`) are 174 and version 9. The
lesson from §10 — check the actual file, don't copy a number forward — applied to this project's own documentation
about itself, not just to the model's claims.

>DRAFT<
If there's one thing this addendum makes me want to say to a judge directly, it's that none of the bugs listed
here are embarrassing to have had — they're the actual evidence the review process works. A project with zero
bugs found after the fact either stopped looking, or is only telling you about the parts that went right. I'd
rather hand over the list of what broke and got caught than a clean story that skips it.
>DRAFT<

---

## Appendix: source documents for anything this draft compressed

- `DECISIONS.md` — the full numbered decision log, exact measurements, code references, rejected alternatives.
- `docs/DECISIONS_ARCHIVE.md` — decisions about things later removed, kept word for word.
- `docs/PROJECT_HISTORY.md` — the full chronological narrative this draft's §3 and §5 are drawn from.
- `docs/TECHNICAL_DEEP_DIVE.md` — mechanism-level detail, named functions and files, for anyone who wants to go
  deeper than §3 above.
- `docs/ARCHITECTURE.md` — system diagram, code layout, API surface, data model, current deployment facts.
- `docs/ROADMAP.md` — what's left before submission, and a terse done-log.
- `docs/RISKS_AND_SAFEGUARDS.md` — the risk/mitigation table, Analyse's specific safeguards, Study/tutor design.
- `docs/FEATURE_MAP.md` — a plain-language tour of Chat, Reveal, Study (including the "in your chat" feature
  named in §11), and Analyse, for a reader who wants the shape of the app before the mechanism.
- `docs/sub-agent-reviews/` — review documents kept as receipts for §4.5's and §11's claims.
- `docs/mockups/analyse-chat-plan.md` — the design plan for the "Ask RIEN about this" feature in Analyse.
- `docs/KIROWEEN.md` — submission logistics and the open checklist (recheck Devpost directly for 2026 specifics).
- `docs/KIRO_WRITEUP_DEVPOST_DRAFT.md` — the short, dense companion version of this same material, for Devpost.
- `git log --format='%ad|%h|%s' --date=short` and `gh api repos/noob-express3000/rien/pulls?state=all` — raw
  commit/PR history, if you want to re-verify or dig into any specific change mentioned above.
