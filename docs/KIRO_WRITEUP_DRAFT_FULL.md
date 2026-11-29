# Kiro usage write-up — full draft (every section written, ~10,000 words)

This is a complete best-effort draft, not the final submission. Every section in `docs/KIRO_WRITEUP_TEMPLATE.md`
marked `[YOUR VOICE]` is filled in here with a genuine first-person attempt, written in your place because our
working time is limited — but every one of those passages is marked `>DRAFT<` at its start and end, so you can
find and replace, trim, or rewrite each one in five minutes rather than from a blank page. Everything NOT marked
`>DRAFT<` is the same verified-fact material from the template, unchanged, because it's already checkable against
the repo and doesn't need a personal voice.

Read the `>DRAFT<` passages critically — I wrote them from what's actually recorded in this session's history
(what you asked for, what broke, what got fixed, the order things happened in), not from imagination, but they are
a stand-in for your own account, not a replacement for it. If any of them say something that isn't true to your
actual experience, that's the most important thing to fix before this goes anywhere.

**Structure, on request**: this draft opens with why the project was chosen (not what it is), moves into what was
actually built, then gives real weight to the pivots — specific things that were tried, didn't work, and were
replaced with something else, including the reasoning for each swap — before a dedicated section on how
delegated sub-agents were used. Section 3.3b is new for this pass and exists specifically to give those pivots
their own place instead of being folded as footnotes into the architecture description.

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

- Built between 2026-11-10 and the submission date. As of this writing: 305+ commits, 70+ pull requests, all
  solo-authored and self-merged — recheck both numbers with `git log --oneline | wc -l` and
  `gh api "repos/noob-express3000/rien/pulls?state=all&per_page=100" --jq length` before quoting, they've moved
  since this draft was written.
- 1,300+ backend tests (`python -m pytest backend/tests -q` from the repo root — rerun this yourself the week of
  submission; it was 912 as of Nov 25, 1,307 a few sessions later, and has grown with nearly every feature since),
  ruff clean, TypeScript strict build, a scripted red-team pass (`docs/redteam-results.md`).
- A 163-move persuasion library (`knowledge/moves.json`), each move gated by board preconditions, carrying an
  evidence label and a backlash-risk score.
- Four simulated personas (stubborn, agreeable, rude, curious) run against the live, deployed API — not a mock —
  to catch regressions no unit test would see.
- Estimated live cost: about $0.006 per conversational turn (from a 197-turn simulation run against the real
  deployed stack).
- Owner-reported spend on the agentic build process itself (separate from the live app's own AWS costs): roughly
  $83 in AWS credits by the time the sound and video work started, and by the most recent check, about 31,000 of
  an original 34,000-unit credit allowance used on the Kiro side — recheck both before quoting, they were
  mentioned at different points in different sessions and may not share the same units or snapshot date.

>DRAFT<
I don't have a clean, single "hours spent" number — this ran across many separate sessions, several of them from
a phone, spread over about three weeks. What I can say honestly: a large fraction of the later sessions were spent
not writing new code but reviewing it — reading sub-agent reports, checking a diff before merging, running the
test suite myself instead of trusting a sub-agent's own "it passed" claim. That reviewing time doesn't show up in
a commit count but it's real, and it's probably the single biggest lesson from using an agent this heavily: the
cost shifts from typing to judging, and judging well takes real attention, not less than writing would have.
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
- **A 163-move library**, each move gated by board preconditions (a small expression language — `requires`/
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
If I were doing a next pass on this, I'd want a pre/post stance measurement with a larger simulated-persona
sample, scored by a model that never saw which engine version produced the reply, rather than one that knows and
might be subtly biased toward the "improved" one. I don't think the current harness is wrong, exactly — I think
it's measuring something real and just coming back honestly uncertain, which is a more useful result than a
falsely confident one would have been.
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
detected. All ten passed on first implementation — worth stating plainly as "no bugs found," not over-claimed as
"found and fixed bugs" when that didn't actually happen.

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

The one rule that *did* move, deliberately and documented at the moment it moved: the "stop" mechanism described
in §3.2. Distress detection was explicitly carved out of that change and is untouched.

### 3.3b Three pivots: tried, failed, replaced

This section exists because a judge reading only "what rien does today" would miss the more interesting story of
what it used to do, why that stopped working, and what the fix actually was. Each of these is a real, dated
reversal, not a smooth upgrade — the project got something visibly wrong first, in a way that was only clear once
it was live, and the record of what happened is more useful than pretending the final design arrived intact.

**The tactic-rotation engine, replaced by the case board (engine v1 → v2).** Already covered in §3.3: v1 picked
one of 11 fixed tactics per turn from an evidence ledger with no memory of the conversation as a whole. It worked
in isolation, and it visibly failed in practice — with no active goal, every tactic looked equally good, so
conversations cycled through them in something close to a fixed rotation, sources got repeated because nothing
remembered citing them already, and the writer occasionally invented a position the participant never stated.
The fix wasn't a tuning pass on v1; it was a different architecture (a case board, a move library gated by
preconditions, a simulated listener predicting reaction before committing to a reply) built to specifically
remove the thing that caused the failure — no memory of the conversation as a whole.

**Capping a behavior, found insufficient, replaced by banning it outright.** The writer model had a habit of
retreating into a question instead of making a point whenever it had nothing sharper to say — "a crutch." The
first fix capped it: two questions in a row were allowed, three running were not. That cap didn't solve the
underlying problem; the model kept leaning on questions right up to the cap's edge. The second fix removed
questions as an ending move entirely — no reply may end on a question, full stop, enforced in code
(`style.question_limited`) and in the writer prompt. The lesson from trying the softer fix first and finding it
insufficient was explicit at the time: a cap only works when going right up to its edge is itself an acceptable
outcome, and here it wasn't.

**A manual correction, replaced by automatic derivation.** Analyse's speaker-labeling bug (detailed in §5) first
got a fix that let the user manually say which speaker was "them." That fix solved the immediate harm but added
a UI decision the user shouldn't have had to make. It was replaced days later with automatic derivation from a
self-identifying label already present in many real transcripts ("Me:"/"You:"), falling back to a neutral,
non-aggressive rendering when no such signal exists — removing the need for a manual step rather than just making
the manual step available.

>DRAFT<
The pattern across all three: the first fix was usually the smallest change that addressed the symptom, and more
than once that turned out to be too small, because it treated a design problem as a parameter to tune rather than
a mechanism to replace. I don't think that's a failure of the first fix exactly — in each case it was the right
thing to try first, since it was cheap and reversible — but it's worth naming that "the obvious small fix didn't
hold" happened three separate times in this project, on three unrelated parts of the system, which makes me think
it's a pattern worth watching for rather than three unrelated coincidences.
>DRAFT<

### 3.6 Analyse and its own guarantees

A later addition, worth its own subsection because it has a materially different safety posture from the main
chat. Analyse lets someone paste or upload any conversation — not necessarily one with rien — and see persuasion
techniques flagged in it, with no persuasion of its own running. Its specific guarantees, enforced in code rather
than promised in prose alone: nothing is stored beyond the single collection window after analysis finishes;
real names in the pasted text are swapped for a fixed pool of stand-in first names before anything reaches a
model, and only restored in the final displayed result, never logged; every quoted finding is checked against
the actual pasted text (a quote the model invented is dropped, not shown); and findings name techniques, never
people — a sentence that labels someone "a narcissist" or diagnoses them is filtered out before display.

A later feature on top of Analyse, "Ask RIEN about this result," lets someone ask a free-form follow-up question
about the specific analysis they just got. It inherits every one of the guarantees above — the server re-applies
the same masking and name-substitution to whatever's asked, the model never sees a real name, and the endpoint is
checked in its own test suite to confirm it has no code path into the persuasion engine or its case-board state,
since "Ask RIEN about this" and the main chat are built on the same underlying model family but must never be the
same conversation.

---

## 4. Where Kiro actually helped — feature by feature

### 4.1 Steering

`.kiro/steering/product.md`, `safety.md`, and `tech.md` carried the product's intent, the numbered safety rules,
and the standard commands (test, lint, e2e, deploy) into every session without needing to restate them each time.
`safety.md`'s numbered rules are specific enough to be checked mechanically — rule 12, "consent and disclosure
must match behaviour," is directly what the custom safety-reviewer agent (§4.4) checks a diff against, and it's
also the rule that caught real problems more than once later in the project (the sound-disclosure bug in §5 is a
direct instance of this exact rule doing its job).

>DRAFT<
The most concrete thing steering did for me: I never once had to re-explain "Exit is the only way out, typing
'stop' means nothing" in a new session. That's a rule with real teeth — if an agent misremembered it even once
and silently reintroduced stop-detection, that would be a real regression, not a style slip. Having it written
down once, in a file every session reads, meant I was relying on a document instead of my own memory across many
separate sessions on a small phone screen, which is exactly the situation where I'd expect to misremember a rule
like that myself.
>DRAFT<

### 4.2 Specs

`.kiro/specs/reveal-experience/` and `.kiro/specs/rien-engine-v2/` (requirements → design → tasks, in that order)
are the two features actually built spec-first in this project. The engine v2 rebuild in particular — case board,
move library, simulated-person prediction, code referee — is the kind of multi-file, multi-week change that a
written requirements/design pass before implementation plausibly prevented from sprawling.

Other specs exist in the repo (`.kiro/specs/3d-arcade/`, `arcade-expansion/`, `hunted-maze/`) for the arcade
feature set that was built in full and then removed entirely once the owner decided one focused path mattered
more than a feature set. Worth mentioning in the write-up precisely *because* it was cut: it shows spec-driven
work being used for something real, not just the feature that survived.

>DRAFT<
Honestly, mixed. For the engine v2 rebuild, writing requirements and a design before touching code was worth it —
that was a genuinely large, interconnected change (a case board, a move library, a simulated listener, a code
referee, all talking to each other), and I don't think I'd have kept it coherent without a design doc to check
work against partway through. For smaller fixes — a disclosure line that's wrong, a scroll bug, a button that
needs to move — a full spec would have been overhead, not help, and that's exactly why most of this project's
later work didn't go through the spec process at all; it went straight to a scoped delegation with enough context
in the prompt to do the job right. I'd keep the spec step for genuinely multi-week, multi-file features, and skip
it for everything else — using it as a default for every change would have slowed this project down a lot for
very little benefit on the smaller stuff, which was most of what happened session to session.
>DRAFT<

### 4.3 Hooks

`.kiro/hooks/safety-guard.json` reruns the safety test suite, the integrity tests, and the red-team script
automatically whenever a file matching the safety/engine/reveal/catalogue/pacing/mirror code paths is saved. This
isn't a hypothetical safeguard — it caught a real regression: widening the persuasion objective's scope (to allow
inferred, not just stated, opinions) let a present-tense factual claim slip through disguised as an opinion, and
the hook's automatic rerun surfaced it the same session it was introduced, fixed with a dedicated belief-detection
regex.

This hook is specific to this project's file layout and safety model, but the *pattern* — "automatically rerun the
narrowest relevant test subset whenever a sensitive file changes, don't rely on remembering to do it" — is general
enough to be worth describing as reusable.

>DRAFT<
Yes, I'd want this pattern in any project with a safety-critical core, not just this one. The thing I'd change:
right now it's scoped to a specific set of file paths, which means it's only as good as that path list staying
current — if a new safety-adjacent module gets added somewhere the hook's matcher doesn't cover, it silently
stops protecting that code. A version of this I'd trust more going forward would tie the matcher to something
more structural than a file-path glob, like an explicit "safety-critical" marker or tag in the code itself, so a
new file can opt in deliberately rather than needing someone to remember to update the hook's own pattern every
time the project's layout shifts.
>DRAFT<

### 4.4 A custom agent

`.kiro/agents/safety-reviewer.json` is a read-only custom agent, scoped specifically to compare a diff against the
numbered rules in `safety.md` and report violations per rule, by file and line — explicitly never allowed to edit
anything itself.

>DRAFT<
Check this against your own actual session history before using it — as of the last time this was looked at,
I don't have confirmation this agent was ever actually run against a real diff, as opposed to being configured
and then not exercised. If that's still true by submission time, say so plainly rather than implying it caught
something it didn't: "we built a dedicated safety-review agent; we haven't yet run it against a real change" is
an honest, still-interesting thing to say, and it's much better than an implied claim that would fall apart under
a judge's first follow-up question.
>DRAFT<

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

A further example from later in the project: a bug report ("the AI is not using code boxes") turned out to be a
half-shipped feature — a renderer for fenced code blocks existed in the frontend, but no prompt anywhere actually
instructed a model to produce them. Delegating the fix surfaced a second, related bug on its own: the tutor's
answer-length trimmer collapsed newlines and could cut a reply in the middle of a fenced block, leaving it
unclosed — found and fixed as part of the same scoped task, with a regression test, not left for later.

The actual review documents are in the repo, not just described here: `docs/sub-agent-reviews/` has eight of
them, verbatim, across five delegated tasks, kept specifically as receipts for this section rather than taking
this section's word for it. `task-owner-feedback-ui-pass`'s review is a good one to point a judge at directly —
it's the review that first caught the fair-vs-manipulation disclosure bug described above, with the exact file
and line, before it was ever raised as a complaint.

>DRAFT<
The honest tradeoff was speed for safety, and it was worth it specifically because of how often the review step
actually found something real rather than just adding a rubber-stamp delay. I could have made every change
directly myself in one long continuous session; delegating to a planner, then a coder, then a reviewer meant each
step had a narrower job and could be checked independently, and more than once that's exactly what caught a
problem — most memorably the disclosure-line bug that got caught, fixed, and then caught again weeks later when
an unrelated change reintroduced the same failure mode by accident. If delegation had only ever come back clean,
I'd call that a slower way to do the same thing a single session could have done. It didn't come back clean every
time, and that's the actual argument for doing it this way.
>DRAFT<

### 4.6 Property-based testing

Already described in §3.4 — Hypothesis-driven tests over the safety filters and the event-log integrity
mechanism, ten properties, all passing on first implementation. State that plainly: it's a stronger, more
specific claim than "we wrote tests," and it's verifiably true from the test file itself
(`backend/tests/test_properties.py`).

### 4.7 Web search and fetch

Used for several narrow, verifiable things across the project's life: checking Kiroween's actual submission dates
and rules (Devpost returned an HTTP 403 to automated fetching at the time this was checked — recorded as an open
unknown rather than guessed at, see `docs/KIROWEEN.md`); verifying citations for `docs/CITATIONS.md`; and, much
later, researching ElevenLabs' actual current product lineup before generating the project's intro video and
sound effects — confirming they offer AI video generation through partner models (Seedance, Kling, HeyGen Avatar,
among others) and not just audio, and checking the Chroma Awards' actual eligibility rules directly against their
published terms rather than assuming (confirmed it's a real, well-funded, ElevenLabs-backed competition, and also
confirmed a short clip alone doesn't meet any category's minimum length requirement on its own — a useful
negative result that avoided wasted effort on an ineligible submission path).

### 4.8 Browser automation / Playwright

`scripts/e2e_ui.py` drives the real UI through consent, chat, reveal, and (historically) the arcade, recording a
fixed count of UI events end to end against the live deployed site, not a mock.

>DRAFT<
Checked: this is the Playwright *library*, called from a standalone script, not the Playwright MCP server — the
repo has no MCP configuration for it. If you want to claim MCP usage specifically in the write-up, check your own
session history for actual MCP-mediated browser tool calls before saying so; as far as this draft's source
material shows, that's not what happened here, and claiming it would be an easy, checkable inaccuracy for a judge
to catch.
>DRAFT<

### 4.9 A decision log as a Kiro-adjacent practice

Not a Kiro feature exactly, but worth describing: every decision and every rejected alternative in this project —
over 70 numbered entries by the later stages of the build — is written down in `DECISIONS.md` with the reasoning
and the measurement that drove it, not just the outcome.

>DRAFT<
This started as a practical necessity, not a plan. Early on I noticed that picking a session back up after a
break meant either re-reading a pile of diffs or just trusting that whatever got built was still right, and
neither of those felt good once the project had real safety stakes attached to it. The log became the thing I'd
actually check before trusting a new change — "does this contradict something we already decided, and if so, was
that intentional?" That's turned out to matter more than I expected going in, especially for a project built
across many disconnected sessions rather than one continuous sitting: the log is effectively the project's memory
across sessions, doing a job my own memory of "what did we decide last time" genuinely couldn't do reliably on
its own.
>DRAFT<

---

## 5. What actually went wrong, and how it got found

Judges evaluating "potential value" and "implementation of Kiro" likely weight *how problems were found and
fixed* more than a clean, incident-free narrative would suggest — a project with zero recorded failures either had
no real scope or isn't telling the full truth about its process. This project's own documentation treats "a test
suite passed" as necessary, never sufficient, and the pattern below is worth naming explicitly: more than once, a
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
*participant's* words, not the AI's. The test suite had never asserted *which* turn's text should appear where,
so it had no way to have caught this; the bug was only visible by looking at a rendered page with real content in
it.

**A disclosure bug caught twice, independently, by the same review process.** A background-audio feature was
built that deepens the chat's ambient sound after turn 8 — a mood-altering effect the project's own sound-design
documentation is explicit must be disclosed, because "a sound that changes your mood without telling you is
itself a persuasion technique." The first implementation showed the disclosure sentence unconditionally, even to
participants whose session never reached turn 8 or whose audio failed to load — a disclosure that could be
literally false. A review step caught this before merge and the fix gated the sentence on the sound actually
having started, not just on turn count. Weeks later, a separate, unrelated UI simplification pass — cutting
"unnecessary" descriptive text across several pages — deleted that same disclosure sentence as part of a general
text-reduction pass, with no awareness of why it existed. The same review process caught it again, independently,
before it reached production a second time.

**A security tradeoff made and documented, not hidden.** Fixing a real Android bug (backgrounding the browser tab
silently discarded the whole session, because the session token lived in `sessionStorage`, which Android Chrome
evicts along with a backgrounded tab) required moving the token to `localStorage`, which persists indefinitely on
a shared device unless something expires it. The fix shipped with that tradeoff named explicitly, and a review
pass flagged the missing expiry before merge — the final version adds a 72-hour expiry matched to the project's
own documented data-retention window, rather than leaving an indefinite-lifetime token as an unexamined side
effect of fixing a different bug.

**A labeling bug that could have reversed who looked like the aggressor.** A later Analyse feature let someone
paste any conversation and see which speaker used which technique. Its first version assumed whoever spoke first
in the pasted text was "the user" — a reasonable-sounding default that turned out to be wrong in a way that
mattered: a real user pasted in a conversation where they were clearly the one being pressured, and the page
rendered them in the same color the app uses elsewhere to mark the aggressor, because the other person's message
happened to come first in what was pasted. The fix went through two iterations — first a manual override the user
could set themselves, then, per a further request, full removal of that manual step in favor of deriving the
answer automatically from a genuine signal already used elsewhere in the codebase for a different purpose (a
"Me:"/"You:" label in the transcript), with a neutral, non-aggressive fallback for the cases where no such signal
exists at all, rather than ever guessing again.

>DRAFT<
If I had to pick the one of these worth telling a judge about in my own words, it's the speaker-labeling one,
because of how it was actually found: not by a test, not by a code review, but by a real person using the real
feature on a real conversation that mattered to them, and immediately noticing the result was backwards. That's
the kind of bug that no amount of unit testing catches, because the test would have to already know which
speaker "should" be the aggressor to write the assertion — and the whole point of the bug is that the code didn't
know that either, and guessed wrong. The lesson I'd pass on: for any feature that labels people (victim, aggressor,
"me" vs "them"), the default behavior when the system genuinely doesn't know should be to say so, not to guess
silently and let the guess look confident.
>DRAFT<

---

## 6. Built mostly from a phone, over a web session

>DRAFT<
A large share of this project's later sessions happened from a phone browser, not a desktop IDE — reading diffs
and sub-agent reports on a small screen, dictating or typing instructions between other things, with no code
editor open beside the chat the way a desktop workflow would have. The clearest thing that broke *because* of
this and wouldn't have on a desktop: a session-loss bug where backgrounding the browser tab on Android silently
discarded the entire chat session, because the token lived in storage that Android Chrome evicts when it
reclaims a backgrounded tab's memory. A desktop browser doesn't aggressively evict background tabs the same way,
so this bug would have been nearly invisible in a typical desktop development loop — it only showed up because
real testing happened on a real phone, doing exactly what someone actually using the site on their phone would
do: switch to another app for a second, then come back.

What was harder: reviewing a long diff or a dense sub-agent report on a small screen, where the natural instinct
to skim is more tempting and more costly than on a wide monitor — I had to be more deliberate about actually
reading test output and diffs in full, rather than trusting a one-line summary, precisely because the summary was
easier to read on a phone than the full diff was. Waiting on sub-agent work with no other screen to glance at in
the meantime also meant more genuinely idle waiting time than a desktop multi-tasking workflow would have had.

What was, unexpectedly, fine or even good about it: the actual bottleneck in this kind of work was never typing
speed — it was decision-making and review — so a phone's slower input didn't cost as much as I'd have guessed
going in. And testing on the exact device real users would use, rather than a desktop browser's mobile emulation
mode, caught at least one real bug (the session-loss issue above) that emulation likely would have missed
entirely, since emulation doesn't reproduce a real OS's actual memory-pressure tab-eviction behavior.

I don't have a precise percentage of phone-time versus desktop-time to offer, but it was the majority of the
later sessions, not a minority — this write-up itself and a large fraction of the bug-fixing sprints described in
§5 happened that way.
>DRAFT<

---

## 7. What got built, then deliberately removed

Not every feature that shipped stayed. The project's history treats removal as a real decision worth recording in
detail, not an embarrassment to leave out:

- **The arcade.** Thirteen games, a 3D maze with a property-tested rule engine (fast-check), a seven-room
  campaign, a live game-playing model with its own call budget — built in full, expanded once, redesigned twice,
  then removed entirely when the owner decided "one focused path" mattered more than a feature set. Its specs
  remain in `.kiro/specs/3d-arcade/`, `arcade-expansion/`, and `hunted-maze/`, and the decisions behind building
  and then cutting it are preserved word-for-word in `docs/DECISIONS_ARCHIVE.md` — not because they're current,
  but because the effort and the reasoning are part of an honest record.
- **The v1 persuasion engine.** A full, working tactic-selection system, replaced by engine v2's case-board design
  once its specific, visible failure mode (conversations cycling through tactics in something close to a fixed
  rotation once no goal was active) was diagnosed from real test chats rather than assumed from first principles.
- **The "typed 'stop' ends the session" safety mechanism**, removed on the reasoning that Exit already serves the
  same purpose without the false-positive risk a text-matching approach inevitably carries.
- **A manual "who is the aggressor" picker in Analyse**, built as the first fix for the speaker-labeling bug
  above, then removed again days later in favor of automatic derivation plus a neutral fallback — a rare case of
  a *safety-relevant UI control* being built, shipped, and then deliberately replaced with something that needed
  no manual step at all, because the better fix turned out to be removing the need for a judgment call entirely
  rather than handing that judgment call to the user.

>DRAFT<
The arcade is the one that's hardest to be purely dispassionate about — it was a genuinely large amount of real,
working functionality, and cutting it entirely rather than shrinking it felt like the harder call in the moment
than the writeup's flat retelling makes it sound. But it was the right call: this project is strongest when it's
one focused, deep thing, and the arcade was pulling attention and scope away from that, even though nothing about
the arcade itself was poorly built. I think that's a useful thing to say plainly rather than imply — removal can
be the correct decision about a good feature, not just a correction of a bad one.
>DRAFT<

---

## 8. What's honestly still uncertain or incomplete

Said plainly, not softened, because the project's own internal documentation treats this kind of honesty as a
design value, not just a submission formality:

- **No real-participant data yet.** Every behavioral measurement so far — engagement variety, tactic repetition
  rates, the v1-vs-v2 comparison — comes from simulated personas, not real people. This is explicitly flagged in
  the project's own roadmap as owner-blocked work, not an oversight.
- **The one metric that didn't clearly pass.** Whether engine v2 actually shifts a participant's stated opinion
  more than its predecessor did not clearly pass its own statistical significance gate on the simulated-persona
  harness. This is recorded as inconclusive rather than rounded up.
- **A large UI/UX redesign pass, plus several follow-on feature additions (a new "Ask RIEN about this" chat
  feature in Analyse, EULA rewrites, sound and video assets), have gone through automated verification —
  type-checking, unit tests, backend integration tests, and in several cases a dedicated semantic review pass —
  but have not all been exercised end-to-end by a human in a real browser as of this writing.** Some pieces have
  been checked live (the Analyse speaker-labeling fix, confirmed against a real pasted conversation); others
  (the new Analyse Q&A popup, the latest Reveal/Study layout, the newest sound mix) have not yet had that pass.
- **The scroll-jitter issue in Replay was investigated with real measurement (simulated CPU throttling), and the
  measured root cause (a layout cost inherent to one-character-at-a-time typing) could not be improved further
  without a bigger change to the typing mechanism itself (batching characters instead of typing one at a time).**
  That bigger change hasn't been built — this is a known, not a hidden, limitation.

>DRAFT<
If I'm being fully honest about what a judge would find if they poked at this hard: the parts of the app built in
the last several sessions (the newest UI layout, the Analyse Q&A feature, the current sound mix) are less
battle-tested by real use than the core engine, which has been through many rounds of live-session scrutiny over
a longer stretch of time. That's not a flaw unique to this project — it's just true of anything built under a
deadline, and I'd rather say it directly than let a judge discover an unpolished corner and wonder what else
wasn't mentioned.
>DRAFT<

---

## 9. Closing: what you'd tell someone starting a similar project

>DRAFT<
Decide, before you start, which specific promises your disclosure text is making — not vaguely, but as checkable
sentences — and then treat any later change to behavior as a change that also has to touch that exact text, in
the same commit, not as an afterthought. The single pattern that caused the most real, found-in-production bugs in
this project wasn't a persuasion-tactic bug or a UI bug — it was disclosure drifting out of sync with what the
code actually did, in both directions: promising something the code didn't do, and later doing something new
without updating what was promised. Both happened here more than once, and both got caught, but only because
checking for exactly that mismatch became a habit, not because it's naturally easy to avoid.

The one Kiro-specific habit I'd tell someone to adopt immediately: don't let a delegated change merge on "the
tests passed" alone if it touches anything a real person will read or experience directly — a disclosure
sentence, a UI label, a safety-adjacent default. Add a review step specifically for that category of change, even
if it feels slower. In this project, that review step is the single thing that caught the same class of real bug
twice, independently, from two unrelated causes. A green test suite never caught either instance of it — a
reader, specifically looking for "does this still say something true," did.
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
- `docs/mockups/analyse-chat-plan.md` — the design plan for the "Ask RIEN about this" feature in Analyse.
- `docs/KIROWEEN.md` — submission logistics and the open checklist (recheck Devpost directly for 2026 specifics).
- `docs/KIRO_WRITEUP_TEMPLATE.md` — the original template this full draft was written from.
- `git log --format='%ad|%h|%s' --date=short` and `gh api repos/noob-express3000/rien/pulls?state=all` — raw
  commit/PR history, if you want to re-verify or dig into any specific change mentioned above.
