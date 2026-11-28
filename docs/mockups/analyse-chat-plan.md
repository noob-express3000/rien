# Plan: chat with RIEN about an Analyse result

> **Status (2026-11-28): built on branch `analyse-ask-rien`, with the owner's defaults for the four open questions below. See DECISIONS.md, the last entry. One change from this plan: the server cannot re-read the pasted chat (it keeps none), so the page sends it with each question.**

Owner's idea (2026-11-28): "imagine the user being able to chat with RIEN in realtime about its analysis." This is a
real, new feature — not a bug fix — so it's scoped here before anything gets built. Nothing in this file is built
yet; it's the design to review and approve or amend.

## What it is

Once Analyse finishes and shows its results (the messenger view, flags, the Summary page), add a small chat
affordance — "Ask RIEN about this" — that lets the person ask free-form questions about the specific analysis they
just got: "why did you flag this line as scarcity, not urgency?", "was turn 4 actually manipulative or just blunt?",
"which of these would you call the worst one?".

## Why this is NOT the same as Study's tutor, and why that matters

Study's tutor already lets someone "Ask RIEN anything" about persuasion in general, with the persuasion engine off.
This is more specific: the questions are about *this particular analysed conversation*, which means the model needs
to see the analysis result (findings, quotes, speaker labels) to answer well — unlike the tutor, which never sees
chat content at all today.

This is exactly the kind of design decision that needs to respect two of this project's existing hard boundaries,
both already established and non-negotiable per `.kiro/steering/safety.md` and this project's own history:

1. **"The tutor and library teach; they never feed the chat's persuasion engine."** This feature doesn't touch the
   persuasion engine at all — it's Analyse-side, not Chat-side — so this boundary isn't actually at risk here, but
   it's worth stating explicitly in the design so nobody later wires this into `engine_v2.py` by accident.
2. **Analyse's own guarantee: "nothing is stored... speaker names never reach the model... the chat is analysed in
   memory."** A chat-about-the-analysis feature must inherit this guarantee fully. It cannot persist the pasted
   conversation, cannot persist the chat-about-it either, and must keep real names out of what any model sees,
   exactly like the existing `pseudonymise`/`restore` pair in `backend/app/analyse.py` already does for the main
   analysis call.

## Proposed design

**Backend**: a new endpoint, e.g. `POST /v1/sessions/{id}/analyse/{job_id}/ask`, modeled directly on the existing
`tutor()`/`quiz_round()` pattern in `engine_quiz.py` (no chat session needed, a simple per-session call cap like
`TUTOR_LIMIT`/`QUIZ_LIMIT`, no chat history stored). The request carries the question text; the server:
- re-pseudonymises the *original* pasted text the same way the initial analysis call did (reusing
  `analyse.pseudonymise`), so the model doing the Q&A never sees real names either — consistent with the existing
  guarantee, not a new carve-out;
- gives the model the pseudonymised chat text, the already-computed findings (label, quote, why, speaker-alias), and
  the new question, nothing else;
- runs under a new prompt file, `prompts/analyse-qa.md` (separate from `prompts/tutor.md` — this isn't the tutor,
  it's narrower and more specific, and conflating the two prompts would make both harder to keep honest about their
  own scope);
- returns an answer with real names restored client-side the same way the original analysis result already is
  (`restore()`), never stored server-side, same "the server holds the result only until collected" lifecycle
  Analyse already uses.

**Frontend**: a corner-trigger popup (reusing the existing `cornerTrigger`/`tutorInline`-style pattern already used
in Study, for visual/interaction consistency) appearing only once an analysis has finished rendering, scoped to that
one result — closing Analyse or starting a new analysis ends the Q&A thread, no cross-analysis memory.

**What it must never do** (explicit, because this is exactly the kind of boundary that's gotten quietly violated by
scope-widening work elsewhere in this project before, and this plan exists partly to make sure it doesn't happen
here by accident):
- Never see or discuss the user's *own* main persuasion chat (the actual Chat feature) — Analyse is for arbitrary
  pasted conversations, which may or may not be the user's own RIEN chat, and this Q&A stays scoped to whatever was
  pasted into Analyse, nothing else.
- Never run with persuasion tactics active — this is an explanatory Q&A, same "persuasion switched off" posture as
  the tutor, enforced by using a dedicated honest prompt rather than reusing any part of `response-writer.md`.
- Never store the question, the answer, or the underlying pasted conversation beyond the single collection window
  Analyse already uses.
- Never let the model invent a verdict about a person ("this person is a narcissist") — the existing Analyse
  guarantee that findings name techniques, not people, must extend to free-form answers too; the new prompt needs
  its own version of that constraint, not an inherited one.

## Open questions for the owner, before building

1. **Scope of what the model can see**: the full pseudonymised transcript plus findings (richer answers, more
   tokens/cost per question), or just the findings and summary (cheaper, but can't answer "what did they actually
   say right before this")? Leaning toward full transcript, since Analyse already reads the whole thing for the
   initial pass and the marginal cost of including it in a Q&A call is small by comparison — but this is a real
   cost/quality tradeoff worth a quick confirmation.
2. **Call cap**: reuse `TUTOR_LIMIT`'s 40-per-session figure, or something smaller/larger specific to this feature?
3. **Multi-question memory**: should a second question in the same Q&A thread remember the first question/answer
   (so "what about the one after that?" works), or should every question be independent? Independent is simpler and
   safer (less to accidentally leak between turns); threaded is a better experience. Worth a quick decision rather
   than guessing.
4. **EULA/consent**: Analyse currently needs no agreement at all ("Study runs under its own session... needs no
   agreement"). If this Q&A feature ships, does it need any disclosure at all, given it doesn't persuade and doesn't
   store anything new? Likely no — but worth confirming against the existing "consent and disclosure must match
   behaviour" rule before shipping, the same way every other feature in this project's history has been checked.

## Implementation estimate, once approved

Small-to-medium: one new backend endpoint reusing an existing pattern closely, one new prompt file, one new
frontend popup reusing an existing component pattern. Comparable in size to the "For You" lesson feature already
shipped in PR #64 — a good real precedent for how long this kind of addition actually takes in this codebase.
