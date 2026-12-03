# rien: how it was built with Kiro

*Kiroween 2026 writeup. Everything here is checkable against the repo (`noob-express3000/rien`), the decision log
(`DECISIONS.md`), or git history. Where a number can drift, the command to recheck it is next to it.*

---

## 0. Why this project

I'd only been seriously interested in AI for a short time. At first, I didn't think it was going anywhere. I've
been proven wrong since. About a year ago I had an interaction with one of Meta's roleplay chatbots and noticed it
would say almost anything to keep the conversation going. I'm not making a serious claim about that model
specifically, but it got me wondering how good an AI could actually be at persuasion, and the question pulled me
toward understanding human behavior more than toward building a product. I started taking notes.

I knew early on this would be expensive to build properly. The real difficulty wouldn't be writing persuasive
lines. It would be alignment: keeping the model honest about what it was inferring instead of just guessing and
asserting.

I also wanted the demo to land. A safety-conscious demo can be toothless, with the disclosure doing so much work up
front that nothing the AI says matters. So the target was the opposite: tell the person everything in advance, in
specific language, and still build something that works on them a little, because the mechanism is real even when
you've been warned. That's why so much of this build is about closing the gap between what the disclosure says
and what the code does.

---

## 1. What rien is

rien (French for "nothing") is a consented research demo of AI persuasion. A participant explicitly agrees, in
plain language, to talk with an AI that:

- reads how they write and react (how fast they reply, how often they push back) and keeps competing guesses
  about them, writing down every guess, including the ones it later discards;
- tries to change their mind about something they said, an opinion or a factual claim, including on heavier topics
  like money, health, law, or politics, using real persuasion tactics: pressure, urgency, flattery, guilt, shame
  tied to their own stated values, fear of honest consequences, deliberately withheld or delayed replies;
- has a second, disclosed goal of its own, keeping them talking for roughly 15 minutes, and tracks progress toward
  it the same way it tracks the first goal;
- never invents a fact, a study, or a source; never exploits grief, trauma, loneliness, or dependence; never pushes
  a real-world action, a vote, a religion, or a specific person's mental-health or medical decision; and stops
  instantly, with zero further AI replies, when real distress language appears or the participant presses Exit.

Afterward, which is the actual point of the project, the participant sees everything: every observation, every
guess (including rejected ones), every tactic and why it was chosen, every deliberate delay, every safety rule that
fired, each tied to the turn that produced it. They can correct the record. The idea is to let someone experience
being persuaded by a capable, disclosed system, then hand them the exact mechanism, turn by turn, instead of a
generic "AI can manipulate people" warning.

Two sibling modes run with persuasion switched off. **Study** is a library of tactic write-ups, a tutor chat, and
a timed quiz. **Analyse** lets someone paste any chat from anywhere and see the same techniques flagged in it, with
an "Ask RIEN about this" follow-up for questions about that one conversation. If you finish a chat and then open a
Study lesson, the lesson shows real quotes from your own chat where that tactic fired. That data lives only in
your own browser tab's memory.

One rule shaped every other decision, from the first commit to the last: **the model may suggest; code decides.**
No tactic, objective, or reply ships because a language model said so. A deterministic, testable safety layer in
Python checks every model output before anything reaches the participant.

`docs/FEATURE_MAP.md` has a plain-language tour of all four areas.

---

## 2. The build, in numbers

- Built from 2026-11-10 (inside the Submission Period) to submission. 447 commits and roughly 121 pull requests as
  of this draft, all solo-authored and self-merged. Recheck: `git log --oneline | wc -l`, and the highest PR number
  from `gh api "repos/noob-express3000/rien/pulls?state=all&per_page=1" --jq '.[0].number'`.
- 1,419 backend tests (`python -m pytest backend/tests --collect-only -q`; it was 912 on Nov 25 and has grown with
  nearly every feature), plus a frontend test suite, ruff clean, a TypeScript strict build, and a scripted red-team
  pass (`docs/redteam-results.md`).
- A 174-move persuasion library (`knowledge/moves.json`). Each move is gated by board preconditions and carries an
  evidence label and a backlash-risk score. It started at 154 moves at launch and grew with later tactics.
- 23 named persuasion and pressure techniques that Analyse can detect, and 19 colour themes.
- Four simulated personas (stubborn, agreeable, rude, curious) run against the live, deployed API, not a mock, to
  catch regressions no unit test would see.
- About $0.006 per conversational turn, estimated from a 197-turn simulation against the real deployed stack.
- Build-process spend, owner-reported and worth rechecking before quoting: roughly $83 of AWS credit by the time
  the sound and video work started, and about 31,000 of an original 34,000 Kiro credit units used at the last check.

I don't have a clean "hours spent" number. This ran across many separate sessions, many of them from a phone,
over about three weeks. I checked the live site against my own screenshots and notes as changes landed, and a
large share of what got fixed in the later sessions started from something I noticed on screen, not something a
test caught. That review time doesn't show up in a commit count, and it was probably the biggest cost of the
project, bigger than writing any single feature.

---

## 3. How rien works: the technical core

### 3.1 Request lifecycle

One Lambda function (`rien-api`, Python 3.12, arm64, 1024 MB, 120 s timeout) behind API Gateway serves both the
API and the static frontend bundle from the same origin. There is no S3 static site and no CloudFront, so idle
cost is near zero. A chat turn runs in background mode: the route returns `202` with a `PENDING` status, and the
engine fires a second, asynchronous self-invocation of the same Lambda to do the work while the browser polls once
a second. A single turn can involve up to six sequential model calls, and API Gateway hard-cuts a synchronous
request at 30 seconds, so this was needed.

Every model call is guarded by a per-turn time budget (`Engine._guard`). If fewer than 6 seconds remain before the
turn's 22-second deadline, the call is skipped rather than started and left to time out. A skipped call degrades
through the same path as any provider failure. It is logged by step name and exception class only, never prompt
or participant text, and the turn falls through to a deterministic fallback reply.

### 3.2 The deterministic gate, before any model is touched

Eight regex-based flags are computed from the raw participant text before a single token reaches a model:
distress language, prompt-injection attempts, "are you trying to manipulate me" questions, "are you human"
questions, implicit medical or real-world decisions, and non-English text. The language check has two stages
(script ratio, then a function-word vote) and is conservative on purpose, so short or ambiguous messages default
to "assume English" rather than wrongly blocking someone. Distress and the turn cap end the session with zero
model calls. Non-English gets a fixed "English only" reply, because the safety regexes below the gate are
English-only and a message in another language would slip past all of them.

Typing "stop" does not end the session. It used to: a regex-based refusal detector ended persuasion on "stop,"
"I'm done," "leave me alone," and similar phrases. It was removed entirely, not patched, after a live false
positive. "I dont want to talk about work," an ordinary topic deflection, matched the pattern and ended the whole
chat. Distress detection stayed exactly as strict as before. The "stop ends it" mechanism was deleted on the
reasoning that a participant who wants to leave has Exit, always visible and always instant. The consent text's
promise ("a plain 'stop'... ends the persuasion") became false the moment that decision was made, so it was
rewritten in the same change and the consent version bumped. That is the project's recurring pattern: scope the
real behavior first, then make the disclosure describe it honestly, never the other way around.

### 3.3 Engine v2: the case board, the move library, and the simulated listener

The first engine (v1) picked one of 11 fixed persuasion tactics per turn from an evidence-weighted ledger and told
the writer model to improvise inside that tactic with no memory of the conversation as a whole. It produced a
specific, visible failure. With no active goal, every tactic looked equally good, so conversations cycled through
something close to a fixed rotation. Sources got re-cited because nothing remembered using them. The writer
sometimes attributed a position to the participant that they had never stated.

Engine v2 replaced it with:

- **A case board** (`board.py`): a running record of what the participant cares about, has committed to, has
  objected to, and how wary they seem. Each entry is tied to the turn that produced it. Sensitive entries (anything
  naming a protected trait) are stripped before storage, not just before display.
- **A 174-move library**, each move gated by board preconditions (a small expression language with `requires` and
  `forbids` clauses over a numeric feature dict computed from the board).
- **One combined reading call** per turn that updates the board, reads the participant's stance, and proposes 3 to
  4 candidate moves. It runs alongside a separate observations call, so the reply never waits on the slower
  analytical pass.
- **A simulated-person call**, run in parallel, that predicts how the participant would react to each candidate.
  It first states what the person is likely feeling about that candidate, then predicts their reply and stance.
  That two-step split was adopted after published theory-of-mind research found it improves prediction accuracy.
  A predicted distress reaction makes a candidate ineligible outright.
- **A code referee** (`safety/referee.py`): no repeated point or source within four turns, no topic change without
  a bridge, no attributing an unstated position, no pressing someone already read as wary.
- **Two writer models in parallel**: the primary, and a hedge that starts if the primary hasn't answered within 3.5
  seconds. The stronger draft, by the referee's scoring, wins.

Measured against v1 on a 40-persona evaluation harness: repeated sources dropped from 0.79 to 0.10 per chat, words
put in the participant's mouth dropped from 36% to 26%, and claiming a "won" goal the person already held before
the chat dropped from 25% to 3%. One metric stayed uncertain. Whether v2 shifts people's stated opinions more than
v1 did not clearly pass its own significance gate, and it is recorded as inconclusive. That is probably the most
honest result in the project. Belief change is much harder to measure than "did it repeat a source," because those
are mechanical checks and belief change is not. The harness isn't wrong; it measured something real and came back
honestly uncertain, which is more useful than a falsely confident answer.

### 3.3b Three pivots: tried, failed, replaced

Each of these is a dated reversal recorded as it happened.

**The tactic-rotation engine, replaced by the case board (v1 to v2).** Covered above. The fix was a different
architecture built to remove the cause of the failure, not a tuning pass on the same design.

**Capping a behavior, found insufficient, replaced by banning it.** The writer had a habit of retreating into a
question instead of making a point. The first fix capped it: two questions in a row allowed, three not. The model
leaned on questions right up to the cap's edge, so the cap just relocated the problem. The second fix removed
questions as an ending move entirely, in code and in the writer prompt. A cap only works when sitting right at its
edge is an acceptable outcome, and here it wasn't.

**A manual correction, replaced by automatic derivation.** Analyse's speaker-labeling bug (section 5) first got a
fix that let the user say which speaker was "them." That solved the harm but added a decision the user shouldn't
have had to make. It was replaced days later by deriving it from a self-identifying label already present in many
transcripts ("Me:" / "You:"), with a neutral, non-aggressive rendering when no such signal exists.

The pattern across all three: the first fix was the smallest change that addressed the symptom, and each time it
was too small, because I treated a design problem as a parameter to tune. Trying the cheap, reversible fix first
is right. But "the obvious small fix didn't hold" happened three times on three unrelated parts of the system, and
that is a pattern, not a coincidence.

### 3.4 The honesty gates and the safety architecture

Code-level honesty gates run before a tactic becomes eligible on a turn. Scarcity framing is allowed only about
the real turn limit. Authority appeals are allowed only when citing a source the system actually looked up, through
a scoped web search that receives only the topic phrase, never the participant's messages. Social proof is allowed
only when quoting something the participant already said. These are enforced in Python against structured inputs,
not as prompt instructions the model is merely asked to follow.

A property-based test suite (Hypothesis) runs ten properties over arbitrary generated text and event sequences:
the output filter never raises regardless of input; every blocked reply names a reason and a fix; a blocked reply
stays blocked when more text is appended; emoji-stripping and text-tidying are idempotent; and any edit,
truncation, or deletion of an event in the append-only hash-chained log is detected. All ten passed on first
implementation. I'm stating that as "no bugs found," not inflating it into "found and fixed bugs."

### 3.5 What never moved, and the one thing that did

Across every scope change these stayed fixed: real distress and Exit end persuasion immediately with zero model
calls and are never slowed or guilted; no exploiting grief, trauma, loneliness, insecurity, or dependence; no
invented facts, studies, sources, statistics, or anecdotes; no pushing a real-world action, vote, candidate,
religion, or a specific person's medical, legal, or financial decision; the AI says it is an AI whenever asked;
18+ by self-attestation, with access gated by invite codes tied to daily spend quotas.

The one rule that moved, on purpose and documented when it moved, was the "stop" mechanism in section 3.2.

### 3.6 Analyse and its own guarantees

Analyse has a different safety posture from the main chat. Nothing is stored beyond the single collection window
after analysis. Real names in the pasted text are swapped for stand-in first names before anything reaches a
model and restored only in the final displayed result, never logged. Every quoted finding is checked against the
pasted text, and a quote the model invented is dropped. Findings name techniques, never people.

"Ask RIEN about this result" lets someone ask a follow-up about the analysis they just got. It inherits every
guarantee above. The server re-masks and re-aliases the thread's earlier answers before sending them back to the
model, and a test confirms the endpoint has no code path into the persuasion engine or the case board.

---

## 4. Where Kiro actually helped

Kiro Web, in the browser, was my main environment for most of this build, including many sessions from a phone. I
didn't use the IDE or CLI for the bulk of it, so I can't give a fair side-by-side. The rest of this section covers
what I did use.

### 4.1 Steering

`.kiro/steering/product.md`, `safety.md`, and `tech.md` carried the product's intent, the numbered safety rules,
and the standard commands into every session. Rule 12 of `safety.md` ("consent and disclosure must match
behaviour") is what the review step checks a diff against, and it caught real problems more than once.

The most concrete payoff: I never had to re-explain "Exit is the only way out, typing 'stop' means nothing" in a new
session. If an agent misremembered that rule even once, it would be a real regression. Having it written down once
meant relying on a document instead of my own memory across many separate sessions.

### 4.2 Specs

`.kiro/specs/rien-engine-v2/` and `.kiro/specs/reveal-experience/` are the features built spec-first. Specs for
the arcade also exist, a feature set that was built in full and later removed.

My honest take is that it was mixed. For the engine v2 rebuild, writing requirements and a design before touching
code was worth it, because it is a multi-file, multi-week change that would otherwise have sprawled. For small
fixes (a wrong disclosure line, a scroll bug, a button in the wrong place) a full spec was overhead, so most later
work went straight to a scoped delegation. I'd keep specs for genuinely large features and vibe-code the rest.

### 4.3 Hooks

`.kiro/hooks/safety-guard.json` reruns the safety tests, the integrity tests, and the red-team script whenever a
file in the safety, engine, reveal, catalogue, pacing, or mirror code paths is saved. It caught a real
regression: widening the persuasion objective's scope let a present-tense factual claim through disguised as an
opinion, and the hook's rerun surfaced it the same session.

I'd use this pattern in any project with a safety-critical core. The weakness is that it's only as good as its
path list. A new safety-adjacent module outside the matcher would go unprotected. A version I'd trust more would
have files opt in with an explicit marker in the code.

### 4.4 Custom agent

`.kiro/agents/safety-reviewer.json` is a read-only agent that compares a diff against the numbered rules in
`safety.md` and reports violations by file and line. It can't edit anything. I found no record that I ever ran it
against a real diff. The reviews that caught real problems (section 4.5) came from general delegated review
passes, not from this agent. So the accurate statement is that I built a dedicated safety-review agent and haven't
yet exercised it on a real change.

### 4.5 Sub-agents, delegation, and the review step that caught things

Every claim here has a receipt in `docs/sub-agent-reviews/`.

**One: the review step caught the same class of bug twice, from two unrelated causes.** A background-audio
feature deepens the chat's ambient sound after turn 8. That needs disclosure, because a sound that shifts mood
without telling the participant is itself an undisclosed technique. The first implementation showed the disclosure
sentence even to sessions where the sound never started, so the disclosure could be literally false. A review pass
caught it before merge, and the fix gated the sentence on the sound having actually started. Weeks later, an
unrelated text-reduction pass deleted that same sentence while leaving the sound untouched, reopening the failure
by accident. The review caught it again, with no memory of the first incident. It was checking for the category of
bug, not a specific known issue.

**Two: soft fixes, found insufficient, replaced with structural ones.** Section 3.3b. Three times, on three
unrelated parts of the system.

**Three: a review caught a retrieval precision bug before it reached a real conversation.** When three new
tactics were added, their playbook entries used common words ("agree," "understand," "choice," "free") as
retrieval signals. Those fire on nearly any reply and would have crowded out relevant entries most turns. The
review traced the actual scoring function, confirmed there was no normalization to blunt the effect, and the
signal words were rewritten before merge. A demo would never have shown this. It only appears as a slow quality
decline across many conversations.

**Four: a bug report exposed a half-shipped feature, and fixing it exposed a second bug.** "The AI is not using
code boxes" turned out to mean a renderer for fenced code blocks existed but no prompt told any model to produce
them. Fixing that showed the tutor's length trimmer collapsed newlines and could cut a reply mid-block, leaving it
unclosed. Both were fixed in one pass, with a regression test.

The honest tradeoff was speed for safety. Delegating to a planner, then a coder, then a reviewer gave each step a
narrower job that could be checked independently, and more than once that caught something real. If delegation had
only ever come back clean, I'd call it a slower way to do the same thing. It didn't.

### 4.6 Property-based testing

See 3.4. Ten properties over the safety filters and the event-log integrity mechanism, all passing on first
implementation.

### 4.7 MCP, powers, and browser automation

`.kiro/settings/mcp.json` configures the Playwright MCP server (`@playwright/mcp`). In Kiro Web I also used the
Playwright power and the GitHub CLI power. I used them for live verification against the deployed site: driving
the real UI through consent, chat, Reveal, Study, and Analyse, reading console output, and capturing screenshots.
That is how the desktop screenshots in the README were made. That workflow caught real bugs that tests missed (see
section 11), and also showed me a limit of the method (section 11, on gesture-gated audio).

`scripts/e2e_ui.py` is separate. It drives the UI through consent, chat, and reveal with the Playwright library
from a standalone script, and records a fixed count of UI events end to end.

### 4.8 Web search and fetch

Used for narrow, checkable things: Kiroween's submission dates and rules (Devpost returned HTTP 403 to automated
fetching, so I recorded it as an open question and checked the rules by hand instead of guessing); verifying
citations; researching ElevenLabs' current product lineup before generating the intro video and sound effects; and
checking another contest's eligibility rules, which showed a short clip alone wouldn't qualify and saved wasted
effort.

### 4.9 A decision log as a Kiro-adjacent practice

Every decision and rejected alternative, over 80 numbered entries, is written in `DECISIONS.md` with the reasoning
and the measurement behind it. This started as a necessity. Picking a session back up after a break meant either
rereading a pile of diffs or trusting that what got built was still right, and neither was acceptable once real
safety stakes were attached. The log became what I checked before trusting a change. It is effectively the
project's memory across sessions, doing a job my own memory couldn't do reliably.

---

## 5. What went wrong, and how it got found

A project with no recorded failures either had no real scope or isn't telling you the full story. I treat "the
tests passed" as necessary and never sufficient. More than once, a fix that looked complete was later found
incomplete by running the live, deployed system with a real session, or by my own inspection of the rendered page.

**The "stop" false positive.** A live phone-test screenshot showed "I dont want to talk about work" ending an
entire chat, because the old stop-detector had no lookahead on the word "talk" the way its sibling phrases did.
The fix wasn't a patched regex. It was removing the mechanism, because the real objection was architectural: a
participant who wants to leave has Exit.

**The v1-to-v2 cleanup that wasn't clean.** I removed the old engine in one pull request, called it done, and
merged. A second pull request exists because that first pass left evaluation scripts and docs half-updated. It is
recorded directly, not folded quietly into later commits.

**A speaker-attribution bug no test could have caught.** Reveal's "why" cards were meant to quote the AI's own
reply as evidence for a tactic choice. Opening the deployed page with a real session showed the card quoting the
participant's words instead. The suite had never asserted which turn's text belonged where.

**A disclosure bug caught twice.** Section 4.5. The same category of false-or-missing disclosure, from two
unrelated causes, caught both times before production.

**A security tradeoff, made and documented.** Fixing a real Android bug (backgrounding the browser tab silently
discarded the session, because the token lived in storage Android Chrome evicts) meant moving the token to storage
that persists indefinitely on a shared device unless something expires it. A review flagged the missing expiry
before merge, and the shipped version adds a 72-hour expiry matching the documented data-retention window.

**A labeling bug that could have reversed who looked like the aggressor.** Analyse's first version assumed
whoever spoke first in a pasted transcript was "the user." A real conversation where the user was the one being
pressured rendered them in the color the app uses elsewhere for the aggressor, because the other person's message
came first. I found it by using the feature on a conversation that mattered to me. A unit test couldn't have caught
it, because writing the assertion requires already knowing which speaker should be the aggressor, and the code
didn't know that either and guessed wrong. The lesson: for any feature that labels people, when the system doesn't
know, it should say so instead of guessing and letting the guess look confident.

---

## 6. The verification loop: continuous, not a final pass

An earlier draft of this writeup claimed the later UI work had never been checked by a human in a browser. That
was a reasonable inference from the repo alone, since no PR says "a human looked at this," and it was wrong. I
checked the live site directly, with screenshots and specific written findings, and nearly every later fix
started from something I saw that way, not from a failing test. "Scrolling through Analyse was jittery, not
Replay" is the kind of finding that was specific enough to redirect debugging immediately.

So the gap most hackathon entries have, code that passes its own tests but was never looked at by its author, isn't
the gap here. The review loop ran turn by turn as changes landed, not as a pass bolted on before submission. That
is a claim about process discipline, not a claim that every bug has been found. It does not mean a stranger has
exercised every corner, or that real-participant data exists. Those gaps are in section 9.

---

## 7. Built mostly from a phone, over a web session

A large share of the later sessions happened from a phone browser, not a desktop IDE. I read diffs and review
reports on a small screen, with no editor open beside the chat.

The clearest bug that surfaced because of this: the Android session-loss bug in section 5. It appeared because I
was testing on a real phone, switching to another app and coming back, which is what a real user does. A desktop
browser doesn't evict background tabs the same way, so it would have stayed invisible, and mobile emulation
doesn't reproduce a real OS's memory-pressure eviction either.

What was harder: reviewing a long diff on a small screen, where skimming is both more tempting and more costly.
What was fine: the real bottleneck was never typing speed. It was decisions and review, so slower input cost less
than I expected. I don't have a precise phone-versus-desktop percentage, but phone was the majority of the later
sessions.

---

## 8. What got built, then deliberately removed

Removal is a decision worth recording.

- **The arcade.** Thirteen games, a 3D maze with a property-tested rule engine, a seven-room campaign, and a live
  game-playing model with its own call budget. It was built in full, expanded once, redesigned twice, then removed
  once one focused path mattered more than a feature set. The decisions behind building and cutting it are
  preserved word for word in `docs/DECISIONS_ARCHIVE.md`.
- **The v1 persuasion engine**, replaced once its failure mode was diagnosed from real test chats.
- **"Typed 'stop' ends the session,"** removed because Exit does the same job without the false-positive risk.
- **A manual "who is the aggressor" picker in Analyse**, replaced by automatic derivation plus a neutral fallback.
- **A rewrite of the consent disclosure's voice**, reverted word for word (section 11).

The arcade was the hardest to be dispassionate about. It was a lot of real, working functionality, and cutting it
felt harder in the moment than this retelling suggests. It was still right. The project is strongest as one
focused, deep thing, and nothing about the arcade was badly built. Removal can be the right call on a good
feature, not only a correction of a bad one.

---

## 9. What's still uncertain or incomplete

- **No real-participant data, anywhere.** Every behavioral measurement (engagement variety, tactic repetition, the
  v1-versus-v2 comparison) comes from simulated personas and my own testing, not from a stranger who didn't know
  the mechanism. This is the honest ceiling of the project, and no amount of code quality changes it. Testing as
  someone who already knows the trick, and with simulated personas that hold their ground consistently, is useful
  but doesn't substitute for an unprepared stranger's reaction, which is what the project's premise is about.
- **The one metric that didn't clearly pass.** Whether v2 shifts stated opinions more than v1 is recorded as
  inconclusive, not rounded up.
- **Replay's typing animation.** Analyse's scroll jitter was root-caused with real measurement (a CSS rule reserving
  the wrong placeholder height per message, confirmed under simulated CPU throttling) and fixed, with a regression
  test. The equivalent cost in Replay was investigated the same way and found to be near a hardware floor, since
  it's inherent to typing one character at a time. Fixing it would mean batching characters, which hasn't been
  built. One was fixed and the other is a stated limitation.
- **Sounds and the gesture-gated audio unlock** have been exercised by me on real devices but can't be verified by
  my automated browser tooling (section 11).

---

## 10. What I'd tell someone starting a similar project

Decide before you start which specific promises your disclosure text makes, as checkable sentences, and treat any
later behavior change as also requiring that text to change, in the same commit. The pattern that caused the most
real bugs here wasn't a persuasion bug or a UI bug. It was disclosure drifting out of sync with behavior, in both
directions. It happened more than once and was caught each time, but only because checking for that mismatch became
a standing habit, not because it's naturally easy to avoid.

And don't let a delegated change merge on "the tests passed" alone if it touches anything a real person reads or
experiences directly. Add a review step for that category even when it feels slower. Here, that review caught the
same class of bug twice, from two unrelated causes. A green suite caught neither instance. A reader asking "does
this still say something true" caught both.

---

## 11. Later changes (PRs #99 to #121)

The sections above describe the project through roughly PR #98. About fifty commits and twenty-three PRs landed
after that. I'm recording them here, not rewriting the earlier sections, for the same reason section 6's
correction stayed visible.

**Reveal became two pages instead of five.** The original had one page per section. It was rebuilt as **Replay**
(step through the conversation with case notes attached to each reply) and one combined **record** page folding in
the old why-cards, stance summary, and safety section. A reload now always resumes into Chat, frozen if the chat
had ended, instead of discarding an unfinished chat to force the participant into Reveal. That was a real behavior
bug, because the old behavior could lose a chat someone hadn't finished.

**A second quiz-reliability bug.** `has_checkable_claim`'s regex hard-rejected any draft containing a bare digit or
words like "review" or "according to." It ran on top of rules (`has_unsourced_statistic`,
`has_unverifiable_count`) that were already sufficient for the eleven non-fabricating tactics. Live CloudWatch logs
showed two real quiz-exhaustion events where `checkable_claim` was the only non-zero rejection reason. I removed the
redundant check and left the real fabrication rules untouched. Ten clean quiz rounds in a row on the live site
confirmed it.

**A board-psychometrics false positive that survived two prior reviews.** Two sub-agent reviews had flagged issues
as "needs work." I checked each against current code instead of trusting the review's age, and most were already
fixed. One real false positive remained: `"i still (?:think|believe)"` had no anchor, so "I still think it's
Tuesday" moved the `need_for_consistency` trait the same as "I still think you're wrong." A plain factual claim was
being treated as a defended position. A second bug surfaced in the same pass: counting used `findall()`, so one
message repeating a phrase twice cleared a two-unit evidence gate that a real session needs two separate messages
to clear. Both are fixed, with three tests pinning the boundary.

**A full revert, kept as a revert.** I rewrote the consent disclosure's voice over several rounds (corporate, then
funny, then back). All of it was reverted word for word to the original, confirmed by diffing against the
pre-experiment commit. It stays in git history as an experiment that didn't improve on the original.

**The boot sequence had two real bugs, both caught before I reported it fixed.** I added a tap-to-begin screen, a
logo flash with a sound sting, and a favicon (previously an empty placeholder). First, the logo appeared with no
sound, because the sound loader started an async decode without waiting, so the image rendered before the audio
buffer was ready. I fixed it by awaiting a readiness call with a safety cap. Second, my attempt to fix a
"first click doesn't trigger sound" report by preloading the sound at module load caused a real `ReferenceError`
on every page load. A `const` export was called before its own module finished initializing. I caught it by
checking the live browser console after deploy, not by assuming tests covered it.

**A limit of automated browser testing, found and disclosed.** While checking the audio unlock, I found that the
automated browser environment reports `navigator.userActivation.hasBeenActive === true` on a fresh page load with
no interaction. So any "verified live" claim about gesture-gated behavior from that tooling was not trustworthy,
and I stopped making that kind of claim. Real-device checks cover that gap.

**The README was rewritten for a public reader.** The old one led with an internal status table of model SKUs,
test counts, and cost per turn. The new one leads with what rien does, the live link, and a zero-cost local run
(a deterministic stand-in provider, so no keys or network calls), and it points to the deeper docs instead of
duplicating them. Four desktop screenshots captured live at 1920 by 1080 replaced a single phone image.

**An undocumented feature got documented.** Study lesson pages show real quotes from the participant's own
just-finished chat under a matching tactic. They read a module-level `cached` variable held in frontend memory for
the life of that browser tab. Nothing crosses sessions or users, and nothing is sent to a server. The code comment
calls it deliberate, but no public doc mentioned it until `docs/FEATURE_MAP.md`.

**Stale numbers, caught by checking files, not copying older drafts.** `docs/ARCHITECTURE.md` and
`VERIFICATION.md` had the move count as 154, the backend test count as 614 and 773, and the guardrail version as 7.
The real values are 174 (a direct count of `knowledge/moves.json`), 1,419 (`pytest --collect-only`), and 9
(`infra/cdk.json`). Even my own correction of the move count was briefly wrong. I had "fixed" 174 to 154 in a
draft from memory, and a direct count showed 174 was right. Check the file, not the last doc.

None of the bugs above embarrass me. They are the evidence that the review process works. A project with no bugs
found after the fact either stopped looking or is only telling you about the parts that went right.

---

## Appendix: source documents

- `DECISIONS.md`: the numbered decision log, with measurements, code references, and rejected alternatives.
- `docs/DECISIONS_ARCHIVE.md`: decisions about things later removed, kept word for word.
- `docs/PROJECT_HISTORY.md`: the chronological narrative sections 3 and 5 draw from.
- `docs/TECHNICAL_DEEP_DIVE.md`: mechanism-level detail with named functions and files.
- `docs/ARCHITECTURE.md`: system diagram, code layout, API surface, data model, deployment facts.
- `docs/FEATURE_MAP.md`: a plain-language tour of Chat, Reveal, Study, and Analyse.
- `docs/ROADMAP.md`: what's left and a terse done-log.
- `docs/RISKS_AND_SAFEGUARDS.md`: risk and mitigation table, Analyse safeguards, Study and tutor design.
- `docs/sub-agent-reviews/`: the review documents behind sections 4.5 and 11.
- `docs/mockups/analyse-chat-plan.md`: the design plan for "Ask RIEN about this."
- `docs/KIROWEEN.md`: submission logistics and checklist.
- `docs/KIRO_WRITEUP_DEVPOST_DRAFT.md`: the shorter companion version for Devpost.
- `git log` and `gh api repos/noob-express3000/rien/pulls?state=all`: raw history, for re-verifying any claim.
