# Devpost writeup — dense draft

Short, technically specific, built to survive a skim (human or automated). Every sentence names a file, a number,
or a specific event — nothing here is a general claim without a receipt. The full narrative version (the "why,"
the honest reflection, the atmosphere/voice discussion) goes on Hackernoon instead; this one is deliberately
compressed, not a summary of that piece.

Target length: well under 1,000 words. Trim further once the real Devpost field size is confirmed — cut from the
bottom up (the numbers section first, the selling points last), since the four numbered facts are the highest-
value content per word.

---

## What rien is

rien is a consented AI-persuasion demo. A participant explicitly agrees to talk with an AI that profiles how they
write and react, tries to change their mind using real tactics (pressure, urgency, flattery, guilt, fear,
withheld replies), and pursues a second disclosed goal of keeping them talking. Core rule: **the model may
suggest; code decides** — a deterministic Python safety layer checks every model output before it reaches the
participant, enforced in code, not just prompted for.

After the chat, the participant sees every observation, every guess (including rejected ones), every tactic
chosen and why, every safety rule that fired — each tied to the exact turn that produced it. Two more modes:
Study (same AI, persuasion off, teaches the tactic it just used) and Analyse (paste any conversation, see the
same techniques flagged in it).

## Numbers

366 commits, 85 PRs (84 merged), solo-built and self-merged, 2026-11-10 to submission. 1,413 backend tests + 42
frontend tests, ruff clean, TypeScript strict, a scripted red-team pass. A 174-move persuasion library gated by
board preconditions. 23 detectable techniques in Analyse. 18 colour themes. Four simulated personas run against
the live deployed API, not a mock.

## Four specific things that happened, not four adjectives

**1. A review caught the same disclosure bug twice, independently, from two unrelated causes.** A background
sound deepens after turn 8 — undisclosed, that's a persuasion technique by the project's own rule. First build:
the disclosure line showed unconditionally, even when the sound hadn't started — reviewed, caught, fixed to gate
on the sound actually starting. Weeks later, an unrelated text-simplification pass deleted that same line while
leaving the sound behavior untouched, reopening the identical failure mode by accident. Caught again,
independently, by the same review process — not a memorized fix, a generalized check.

**2. The same fix-shape failed and got replaced three times, on three unrelated systems.** The v1 engine (11
fixed tactics, no memory of the conversation) was replaced by a case-board architecture after its failure mode
(near-fixed tactic rotation) was diagnosed from real test chats. Capping "questions as a crutch" at two-in-a-row
was tried, found insufficient (the model rode the cap's edge), replaced with an outright ban. Analyse's
speaker-labeling bug got a manual-picker fix first, then automatic derivation from a real signal ("Me:"/"You:"
labels) once the manual step itself was recognized as the wrong fix. Same shape, three times: cheap fix tried
first, measured insufficient, mechanism replaced — not tuned further.

**3. A review caught a precision bug in retrieval logic before it reached a real conversation.** Three new
tactics' matching playbook entries used common words ("agree," "understand," "choice," "free") as retrieval
signals — common enough to fire on nearly any reply. Traced the actual scoring function (pure word-overlap, no
normalization), confirmed the risk, rewrote the signals before merge.

**4. Fixing a bug report surfaced a second bug on its own.** "The AI isn't using code boxes" was a half-shipped
feature: a renderer existed, no prompt told any model to use it. Fixing it surfaced a related bug — the tutor's
answer-trimmer could cut a reply mid-fence, leaving it unclosed. Found and fixed in the same pass, with a test.

Twelve real review documents are in the repo (`docs/sub-agent-reviews/`) as receipts for all four.

## What's honestly still open

No real-participant data — every behavioral measurement is simulated personas plus the owner's own testing, not
an independent stranger who didn't already know the mechanism. One evaluation metric (did engine v2 actually
shift opinions more than v1) didn't clearly pass its own significance gate — recorded as inconclusive, not
rounded up.

## Repo

`github.com/noob-express3000/rien` — `DECISIONS.md` for the full numbered decision log, `docs/sub-agent-reviews/`
for the review receipts, `docs/PROJECT_HISTORY.md` for the full narrative.
