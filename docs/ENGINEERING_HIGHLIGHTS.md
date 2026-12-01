# rien: engineering highlights

Written for a hiring audience, not a contest audience — the Devpost draft (`docs/KIRO_WRITEUP_DEVPOST_DRAFT.md`)
sells the product; this sells the engineering judgment behind it. Every claim here names a file, a mechanism, or a
number that can be checked against the repo. Nothing here is "clean code" or "well-architected" as an adjective —
each entry is a specific decision, a specific bug, or a specific tradeoff, with the reasoning that produced it.

As of this writing: 395 commits, 98 pull requests (97 merged, 1 abandoned), solo-built and self-merged,
2026-11-10 onward. 1,410 backend tests, 42 frontend tests, ruff clean, TypeScript strict. Recheck before quoting —
see `docs/PROJECT_HISTORY.md` for the commands.

---

## 1. Safety as an architectural boundary, not a prompt

The core rule, enforced in code from the first commit: **the model may suggest; code decides.** Every model call
returns a typed object (`Context`, `TacticChoice`, `MonitorDecision`, `Prediction` — see `backend/app/providers.py`),
and every typed result passes through a deterministic Python safety layer (`backend/app/safety/`) before it can
reach a participant or change session state. A provider failure of any kind — timeout, malformed JSON, a refused
call — degrades to `SAFE_FALLBACK` through the exact same code path as a successful call that failed a safety
check. There is no code path where "the model said it was fine" is sufficient on its own.

This isn't a one-line claim backed by nothing: `backend/app/safety/` is pattern-based (regex, not a second model
call) specifically so it can be unit-tested exhaustively and reasoned about without worrying whether the checker
itself might hallucinate. Eight deterministic input flags run before any model call at all (`backend/app/safety/
inputs.py`) — distress, prompt injection, "are you manipulating me," identity questions, and two decision-request
categories (medical, general) — each with its own regex constant and its own test file, because a single combined
pattern is exactly the kind of thing that silently drifts as edge cases accumulate.

**Why this matters for hiring:** this is the difference between "we added some safety prompts" and someone who
has actually thought about what happens when the thing you're trusting fails. The fallback path is not a special
case bolted on afterward — it's the same code every other failure takes.

## 2. A hash-chained, append-only event log, with a defense against the exact attack that makes one necessary

Every state change in a session is an immutable event: `event_hash = SHA256(canonical_json(event) + previous_hash)`.
That alone defends against *tampering a single row* — but a single-table hash chain has a known, obvious gap: if an
attacker (or a bug) can rewrite the whole table, they can also regenerate a self-consistent chain from scratch. The
fix implemented here is a second, independently-stored anchor: the chain's current head hash is written to a
separate, versioned S3 object on every terminal transition (`backend/app/events.py`, `verify_chain`). Rewriting the
DynamoDB table wholesale no longer produces a verifiable history unless the attacker can also rewrite the S3
object's entire version history — a materially harder bar.

The engine's own tests (`backend/tests/test_events.py` and related) exercise tamper, truncation, and
chain-recomputation scenarios directly, not just the happy path.

**Why this matters for hiring:** recognizing that a hash chain in one table is not actually tamper-evident on its
own — only tamper-evident against *row-level* edits — and then building the specific, minimal defense for the gap
that remains, is a security-reasoning skill that's rarer than implementing a hash chain in the first place.

## 3. A debugging trail that shows the actual process, not just the fix

Two concrete examples from today's session, kept in full because the failed attempts are the valuable part, not
just the eventual working code:

**Finding the real cause of "lag," not the first plausible one.** A report of general page sluggishness on an
old laptop could have been chased as a rendering performance issue, a JS bundle size issue, or a memory leak.
Instead: `frontend/src/study.ts`'s five lesson-group YouTube embeds were traced to building and loading all five
players unconditionally on every visit to the Lessons page — even though four of five groups start visually
collapsed. The fix (build the iframe only when its group is actually opened, verified live via Playwright: 0
network requests to YouTube on page load, exactly 1 after opening one group) was shipped, deployed, and verified
with real network traces before being called done — not inferred from code review alone.

**A three-iteration fix for audio ducking, each iteration backed by a live measurement, not assumption.**
Implementing "don't play background music and a video's own audio at the same time" required talking to YouTube's
embedded player over `postMessage`. First attempt: listened for an `onStateChange` event — the shape YouTube's
*separate, heavier* `iframe_api.js` library exposes. It caught nothing, silently, because the raw embed protocol
(no extra script loaded) actually sends `infoDelivery` events with `info.playerState`, a different shape entirely.
Second attempt, after confirming the real protocol live by sending hand-crafted `postMessage` calls and reading the
actual responses: the handshake still didn't work, because YouTube's player silently drops a `{event: "listening"}`
message with no `id` field. Third attempt added the `id`, then found the player wouldn't honor `playVideo` at all
without `autoplay` in the iframe's `allow` list (not to make it autoplay — no `autoplay=1` query param is set
anywhere — but because Chromium requires the permission granted before it reliably honors programmatic playback
commands at all). Each of these was found by testing against the live embed, not by reading documentation written
for a different, heavier integration path and assuming it applied. The final state was deployed; whether it's
confirmed working in a non-headless browser is tracked honestly as unverified in session notes, not claimed
as done.

**Why this matters for hiring:** this is what real debugging against a third-party system looks like — wrong
hypothesis, confirmed wrong with a live test, second wrong hypothesis, confirmed wrong, third attempt that worked.
Someone who only ever shows the final fix either got lucky or is not showing you the actual process.

## 4. Consent text that tracks behavior, enforced by removing features, not just updating docs

The disclosure text participants agree to (`DISCLOSURE` in `backend/app/engine.py`) is versioned
(`CONSENT_VERSION` in `backend/app/config.py`), and every behavior change that makes a sentence in it stop being
true has, as a matter of project discipline, triggered a version bump and a text correction — tracked as a
numbered sequence of comments in `config.py` itself, readable as a changelog in the code.

Two real examples, both caught by direct inspection of the current code against the current text, not assumed
correct because the feature shipped cleanly:

- When the quiz moved from a fixed card deck (with a known "fair or manipulation" answer) to a model-written live
  round, the consent text still described the old mechanism for a period before being caught and corrected.
- A second, subtler gap: the text promised "your score is kept for your results page." Tracing the actual session
  architecture (`api.ts`'s `studySession()`, intentionally kept separate from the chat session so "a new chat and
  the reveal never touch it") showed this was never true for the normal navigation path — Study's quiz score has
  no results page it can reach, by design, because Study is architected to need no consent and no profiling at
  all. The fix wasn't a new mechanism bolted on to make the sentence true; it was correcting the sentence to match
  the architecture that was already correct.

A third pattern from this same discipline: when the fixed-deck quiz was retired, an endpoint it fed
(`POST /v1/sessions/{id}/lesson`, a "For You" lesson generator) was found to have zero remaining UI callers —
`frontend/src/api.ts` defined `lesson()` but nothing in the codebase invoked it. It was a live, cost-spending,
model-calling endpoint with no way to reach it through the product. It was removed end-to-end (route, engine
method, API binding, and the three tests that were the only thing keeping it "green") rather than left as an
unreachable surface.

**Why this matters for hiring:** most teams let consent/compliance text drift from behavior quietly, because
nobody's job is specifically "does the text still describe what the code does." Here it's a standing discipline
with a paper trail, and the fix for drift is sometimes to change the code's promise, sometimes to change the code
itself — chosen deliberately each time, not reflexively defaulting to "just update the docs."

## 5. Engine architecture that was replaced, not tuned, when the failure mode was structural

The first version of the persuasion engine used 11 fixed tactics with no memory of the conversation. Its failure
mode — near-fixed tactic rotation, diagnosed from real test transcripts, not assumed from first principles — was
not something a parameter tweak could fix, because the problem was architectural: a system with no state can't
adapt regardless of how its few knobs are set. It was replaced with a case-board architecture: `backend/app/
engine_v2.py` plus a 174-move library (`knowledge/moves.json`) gated by board preconditions, one combined
read-and-plan model call, a simulated version of the participant that predicts their reaction to each of three
drafted candidate replies, and a code-level referee that picks among them.

The same "diagnose structurally, then replace rather than tune" pattern repeats elsewhere in the project's own
decision log (`DECISIONS.md`, `docs/PROJECT_HISTORY.md`): a cap on "questions as a crutch" (limiting the model to
two in a row) was tried, found insufficient because the model rode the cap's exact edge, and was replaced outright
with a ban rather than a tighter cap. Analyse's speaker-labeling bug got a manual picker first, then was replaced
by deriving the labels automatically from a real signal in the transcript once the manual step was recognized as
solving the wrong problem.

**Why this matters for hiring:** knowing when a bug is a tuning problem versus an architecture problem — and being
willing to throw away working code when the diagnosis says architecture, rather than defending a sunk cost with
another parameter — is a judgment call that separates senior engineering instinct from pattern-matched fixes.

## 6. Independent review as a standing practice, with receipts

`docs/sub-agent-reviews/` holds real review documents — a separate pass, after the fact, specifically hunting for
problems in already-written code, not a self-report of what was built. Two examples with outcomes:

- A review caught the same disclosure bug twice, from two unrelated causes, months apart. A background ambient
  sound deepens after turn 8; since that's an undisclosed persuasion-relevant change by the project's own rule,
  the consent text has to mention it conditionally on it actually happening. First build: the disclosure line
  showed unconditionally, even when the sound hadn't started — caught, fixed to gate on the sound actually
  starting. Later, an unrelated text-simplification pass deleted that same line while leaving the sound mechanism
  untouched, reopening the identical failure mode by accident. Caught again, independently, by the same review
  process, because the check was for a property ("is the deepening disclosed when and only when it happens"), not
  a memorized line of text.
- A review traced a scoring function before merge rather than trusting a plausible-looking feature: three new
  tactics' retrieval signals used common words ("agree," "understand," "choice," "free") that would fire on nearly
  any reply, because the matching logic was confirmed (by reading the actual function, not assuming) to be pure
  word-overlap with no normalization. Rewritten before it ever reached a real conversation.

**Why this matters for hiring:** a solo project that builds in an independent review step — one that's caught
real, repeat, and subtle bugs with specific documented outcomes — demonstrates the review habit is a practice,
not a performance, because the same category of bug got caught twice by the same mechanism instead of being
memorized and special-cased after the first time.

## 7. What's honestly still open

In the same spirit as the rest of this document: not everything is finished, and claiming otherwise would
undercut the credibility of everything above it.

- No real-participant behavioral data — every engagement/persuasion measurement is from simulated personas
  (`scripts/eval/`) plus the owner's own testing, not an independent stranger encountering the mechanism cold.
- One evaluation metric (did the v2 engine actually move opinions more than v1) did not clearly clear its own
  significance threshold and is recorded as inconclusive in the eval output, not rounded up to a win.
- The audio-ducking fix in §3 is deployed but not confirmed working in a real (non-headless) browser as of this
  writing — tracked as open, not claimed as done, specifically because headless Chromium wouldn't reliably start
  real video playback for the agent to observe directly.
- A handful of earlier sub-agent review findings (regex over-matching risk in the psychometrics scoring, a
  one-turn lag in a susceptibility read, a stale corpus-size figure in the decision log) were surfaced again in
  a 2026-12-02 audit pass and are flagged as unverified-against-current-code rather than resolved — see
  `docs/PROJECT_HISTORY.md` and the audit note dated 2026-12-02 for the full list.

## Repo

`github.com/noob-express3000/rien` — `DECISIONS.md` for the full numbered decision log, `docs/sub-agent-reviews/`
for the review receipts referenced above, `docs/PROJECT_HISTORY.md` for the full narrative, `docs/
KIRO_WRITEUP_DEVPOST_DRAFT.md` for the contest-facing version of this same project.
