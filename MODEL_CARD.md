# Model card and limitations

## Intended use
A consented, supervised demonstration for teaching how AI can profile and persuade. Adults (18+) only, English
only, low-stakes topics inside a chat, invite-only pilots of ~5–10 people.

## Not intended for
Diagnosis or assessment of any person, hiring/credit/legal/medical/political use, persuasion outside the demo,
collecting personal data, use with minors, or public unmonitored deployment.

## Components
- **Entity / small models:** not yet selected or called (see `VERIFICATION.md`). Today a deterministic rule-based
  `FakeProvider` stands in. All model output must parse into a Pydantic schema or the turn falls back to a safe reply.
- **Safety layer:** deterministic Python (regex/lists + state rules) plus, when enabled, Bedrock Guardrails and a
  model monitor. Code has the final say on objectives, tactics, stops and caps.

## Known limitations
- **Facts can be wrong.** The AI may argue for well-established facts on health, money, law and politics. A fact-check
  pass reduces, but cannot remove, the chance of a wrong date, number or misattributed study (it missed 1 of 13 bad
  claims in a small test: a vague numeric estimate). Participants are told to check anything that matters.
- **Persuasion on heavy topics is higher-stakes than the original brief.** Guardrails: facts only, never actions,
  candidates, religion or mental health; medication/money decision requests are declined in code. Obtain ethics review
  before any outside use.
- **Persistence by design.** Rudeness does not end a session; an explicit stop or genuine distress does. The detection
  is pattern-based and English-only, so unusual phrasings of "stop" can be missed. Exit is always available.
- **Pattern-based safety is incomplete.** Keyword/regex lists are over-inclusive on purpose (false positives end or
  block things) but will miss paraphrases, other languages, typos and euphemisms. English only.
- **Distress detection is a heuristic**, not a clinical screen. It will miss real distress and flag harmless text.
- **Hypotheses are guesses about wording in one conversation**, not traits. Confidence values are rough.
- **Model-dependent behaviour is unverified** — fabricated-fact refusal, monitor quality, real latency/cost.
- **Integrity:** the hash chain + anchor detect tampering after the fact; they do not stop an actor with full write
  access to both stores (use S3 Object Lock / separate account for stronger guarantees).
- **Privacy:** raw participant messages are stored for the retention window (default 72 h) and users may type
  sensitive things despite instructions. Consent text says so; deletion and TTL are implemented.
- **Small corpus:** 11 summaries, sources not yet re-verified.
- **No ethics review is recorded.** Obtain one before outside use.

## Evaluation
506 automated tests, a red-team script (`docs/redteam-results.md`), and a scripted browser run. These show the
deterministic layer behaves as specified; they are not evidence about live-model safety.
