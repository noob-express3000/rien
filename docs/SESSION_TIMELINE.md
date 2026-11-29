# Timeline of this project, and a note on what I actually remember

Two different kinds of record below, kept visibly separate on purpose.

**Part 1** is reconstructed from the repo's own history (commit dates, PR titles, `DECISIONS.md`) — real and
checkable, but secondhand to me: I was handed a summary of this period at the start of the current conversation,
not present for it turn by turn.

**Part 2** is this current conversation, start to finish, which I have complete and in order, not summarized.

If you want a timeline you can trust independent of my memory either way, the commands at the bottom regenerate
both halves directly from the repo.

---

## Part 1 — before this conversation (reconstructed from commit/PR history, not directly remembered)

- **2026-11-10** — Initial commit. The consent-gated conversation engine, safety policy, hash-chained event log,
  reveal and report mechanism; Bedrock/DynamoDB adapters, frontend, CDK stack, a red-team script, docs and
  steering, all landed the same day. PR #1 (a pitch document, pre-dating the "rien" name) opened and was never
  merged.
- **2026-11-10 to 11-13** — the engine and safety spine: honesty gates, the hash-chained event log, invite codes
  stored only as a hash, the 72-hour retention window.
- **2026-11-13 to 11-16** — the retro CRT shell, reply pacing, four simulated personas built to test against the
  live API. Nov 16: the owner asked for a more aggressive persuader and the consent text was rewritten to match,
  rather than the behavior quietly outrunning the disclosure.
- **mid-November** — the arcade (13 games, a 3D maze, a campaign) built, expanded, redesigned twice, then removed
  entirely on 2026-11-19 ("Remove the Arcade for now") in favor of one focused path.
- **2026-11-20** — Engine v2: the case board, the 174-move library (started smaller, grew with every later
  feature), the simulated-listener prediction step, the code referee. Replaced the v1 tactic-rotation engine
  after its specific failure mode (conversations cycling through tactics once no goal was active) was diagnosed
  from real test chats.
- **2026-11-21 to 11-24** — cost/safety pass (daily spend cap, invite quotas), Analyse's first version, the
  question-ending ban (after a softer cap was tried and found insufficient), arcade leftovers removed from the
  data model.
- **2026-11-25** — the "stop" mechanism removed entirely, not patched, after a live false positive ("I dont want
  to talk about work" ending a whole session) — Exit became the only way out, by owner decision.
- **PRs #2 through #57** — the steady, mostly single-purpose feature/fix work that built up the app described
  above; see `DECISIONS.md` and `git log` for the complete record.

## Part 2 — this conversation, in the order it actually happened

- **PR #58 (2026-11-26)** — Analyse shows a full conversation as chat bubbles; a shared fixed-corner trigger
  introduced, later reused by Study and Replay.
- **PR #59** — fixed a Rewind bug: a nudge (idle follow-up) was rendering as if it were the previous turn's reply.
- **PR #60** — a light touch-up to Reveal: an arrow glyph that never rendered in some font fallback chains, fixed
  with plain ASCII; a little more breathing room in the score panel.
- **PR #61** — the "RIEN is flat" fix: widened the engagement-move rotation, capped how often any one move could
  repeat. Found and fixed a real bug in the same pass: a placeholder-echo safety check had been silently reading
  a field that was never populated, making it a permanent no-op.
- **PR #62** — regenerated the Dr. Nefarious intro video via ElevenLabs/Seedance 2.5, compressed to fit the
  Lambda response-size limit.
- **PR #63** — wired all 17 ElevenLabs sound files into the app, with the original synthesized sounds kept as an
  automatic fallback. A semantic review caught a false-disclosure bug before merge (a line claiming the
  background sound had changed, shown even when it hadn't) — the first of two times this exact bug class got
  caught.
- *(a research/writing stretch: the Kiroween rules, the Chroma Awards' real eligibility terms, the demo script,
  the 10,000-word Kiro writeup template)*
- **PR #64** — the big owner-feedback UI pass: menu-centric navigation, Reveal/Study/Analyse redesign, a real
  Android session-persistence bug fixed (tokens moved from `sessionStorage` to `localStorage`). A review caught
  the *same* false-disclosure bug class reappearing from an unrelated text-simplification pass — caught twice,
  independently.
- **PR #65** — restored the fair-vs-manipulation quiz dimension as a toggle; disclosed the new timed quiz in the
  EULA; removed a focus-ring artifact.
- **PR #66** — the tutor's fenced-code-block renderer existed but no prompt told any model to use it; fixed, and
  found a related bug (the answer-length trimmer could cut a reply mid-fence) in the same pass.
- **PR #67** — the EULA rewritten in a darker, horror-comedy voice, every disclosed fact and test-pinned phrase
  checked to survive the pass.
- **PR #68** — Replay's controls moved to a sticky bar; a real background-replay bug fixed (navigating to another
  tab didn't stop Replay's typing/ticking/scrolling); the scroll-lag root cause found and fixed.
- **PR #69, #70, #71** — Analyse's "whoever speaks first is you" bug, found from a real screenshot where the
  actual victim was rendered in the aggressor's color. Fixed first with a manual picker, then — per a follow-up
  request — replaced with automatic derivation from a real signal ("Me:"/"You:" labels) and a neutral fallback,
  then extended to the single-named-speaker edge case.
- **PR #72** — "Ask RIEN about this result," a new Analyse feature, built against a design plan written first;
  pseudonymization verified end to end, confirmed no code path into the persuasion engine.
- **PR #73** — the EULA trimmed for filler after the horror-voice pass added too much; sound now suspends when
  an Android tab backgrounds.
- **PR #74** — cross-question memory added to Analyse's Q&A feature; the Analyse scroll-jitter bug root-caused
  (a CSS placeholder-height mismatch) and fixed, with real before/after measurement.
- **PR #75** — five new technique labels added to Analyse's detection list.
- **PR #76** — Study's quiz controls pinned so they can't scroll off-screen; the tutor's code-box instruction
  narrowed back to actual code only.
- **PR #77** — a round of fixes from real mobile screenshots: the disabled chat input finally looked disabled,
  the Safety page stopped fragmenting one intervention into several cards, Reveal's empty/score pages got real
  layout — plus five new color themes, added mid-task on request.
- **PR #78** — three of the five new Analyse labels promoted to real, usable moves in Rien's own engine; two
  deliberately left Analyse-only as a flagged judgment call. A review caught a real precision bug in the new
  playbook entries' retrieval signal words before merge.
- **PR #79** — a visual-hierarchy pass on Reveal (primary/body/aside), no content removed.
- **PR #80** — Study's Lessons page made collapsible, entries given real card styling.
- **PR #81** — a cleanup pass: stale "163-move" references corrected to the real current count, two real lint
  violations fixed, scratch review files rescued into the committed record.
- **Several long conversational stretches throughout**, not tied to a specific PR: explaining how goal-closing
  and topic-switch rules actually work from the real code, drafting `docs/HUMANIZE_COPY.md` (a list of static
  text worth rewriting), checking whether a `$3` spend drop was a breach (concluded: almost certainly this
  session's own deploy/test activity against the live API, not an intrusion), and — twice — correcting an
  assessment I'd made: once about whether the EULA still referenced Dr. Nefarious (it didn't, by then), and once
  more consequentially about whether anyone had actually verified the recent UI work visually (they had — you
  had, continuously, which the writeup now says correctly).

---

## Regenerating this yourself, independent of either half above

```
# Full PR history with merge timestamps
gh api "repos/noob-express3000/rien/pulls?state=all&per_page=100" \
  --jq '.[] | "\(.merged_at // "unmerged")|\(.number)|\(.title)"' | sort

# Full commit history with dates
git log --format='%ad|%h|%s' --date=short

# The numbered decision log, with reasoning and measurements for each entry
cat DECISIONS.md
```
