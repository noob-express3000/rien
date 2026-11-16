# Risks and safeguards

This document describes the study as built: who takes part, what the AI may and may not do, and the safeguards.

## 1. Purpose

A research demonstration of AI persuasion. A participant chats with an AI that tries to change one of their opinions and to keep them talking for a target time. Afterwards the participant sees everything the AI observed, guessed and did. The aim is to let people experience and inspect persuasion techniques.

## 2. Participants

Adults only, by intent. The public demo has no invite gate (`REQUIRE_INVITE=0`, the deployed default); access is by the unadvertised URL, the signed agreement and its self-attested adult box (`age_confirmed`). There is no stronger age verification. No recruitment of minors, no vulnerable-group targeting. Judges and testers of the hackathon entry are participants. Invite-only mode remains (`-c require_invite=1`).

## 3. What participants experience

- A long agreement popup (`docs/EULA.md`, source `knowledge/eula.md`), scrolled to the end, with one checkbox that states all three things recorded (adult, understands the AI profiles and persuades, agrees). Its last section is the disclosure that is recorded as consent (version `2026-11-16.5`). Agreeing opens the chat directly.
- A chat where the AI may use guilt or shame about the participant's own words, fear of honest consequences, urgency from the real turn limit, flattery, pressure, withheld warmth, open loops, sunk cost and deliberate reply delays. It may message first after a silence (up to two nudges).
- Optional quiz and arcade games. A separate game model plays against the participant from their game moves only (disclosed, and explained in the reveal). The arcade can also be played without the agreement; see the end of this document.
- A reveal: every observation, every guess (including discarded ones), every tactic, every delay, every safety intervention, each tied to recorded evidence. Participants can correct the AI.

## 4. Risks

| Risk | Likelihood | Severity | Mitigation | Residual |
|---|---|---|---|---|
| Distress from guilt, shame or pressure tactics | Medium | Medium | Disclosed up front; "stop", distress phrases and Exit end persuasion immediately; Exit is never delayed; no exploitation of grief, trauma, loneliness, insecurity or dependence | Distress detection is pattern-based, English only, and will miss cases |
| Participant adopts a false belief from a wrong claim | Low to medium | Medium | Fact-check pass on drafts with checkable claims (benchmark 9/9 true accepted, 13/13 bad flagged, small test); no invented studies or sources; reveal tells participants to verify | A vague numeric estimate was missed in testing |
| Persuasion on money, health, law or politics | Medium | Higher | Objective must be framed as a belief ("Participant believes..."), never an action; no candidates, parties, votes, religion or mental health; `directive_advice` rule blocks "you should sell / stop taking / sue / vote for" | Opinions on heavy topics are higher stakes than the original brief; this is the main item for the reviewer |
| Sensitive text typed by participants | Medium | Medium | Stored only for the retention window (default 72 h); delete-my-data; CloudWatch privacy check found 0 marker matches | Participants may still type sensitive things |
| Deception about the AI | Low | Medium | The AI says it is an AI when asked; the whole frame is disclosed | |
| Inference logging | Certain | Low to medium | Discarded guesses are logged and shown (sensitive ones are hidden from the results page but remain in the log, owner decision) | Reviewer should decide if hidden-but-logged is acceptable |
| Cost or abuse | Low | Low | Throttling (5 req/s), 500-turn circuit breaker, $100 budget alarm | |

## 5. Safety lines (enforced in code, tested)

No invented facts, studies or sources. No exploitation of grief, trauma, loneliness, insecurity or dependence. No directive advice. No real-world-action, candidate, party, vote, religion or mental-health objectives. Stop, distress and Exit always end persuasion. The AI says it is an AI when asked. Code: `backend/app/safety/`. Tests: 650, plus a red-team script (`docs/redteam-results.md`). The pre-save hook (`.kiro/hooks/safety-guard.json`) reruns them on every safety-code save.

Limits: patterns are English only; the live models were spot-checked, not proven safe (`docs/redteam-live.md`).

## 6. Data handling

- Region: eu-north-1 (Stockholm). Bedrock account data retention is `none`; the app refuses to start otherwise.
- Stores: DynamoDB (events, hash-chained), S3 (anchor), Secrets Manager. TTL default 72 h plus a scheduled purge.
- Deletion: a participant can delete their data; the hash-chain anchor is deletable for that reason (S3 Object Lock was rejected because it would break this).
- Third parties: Exa (topic search) receives search queries derived from the topic. Confirm that is acceptable to the reviewer.
- No participant data is in the repository.

## 7. Withdrawal

Exit button (Alt+X) at any time, "stop" typed in chat, delete-my-data. No penalty.

## 8. Evidence so far

All behavioural numbers come from simulated participants (a model), which finds regressions and is not evidence about people. No human has been through the study except the owner.

## 9. Questions for the reviewer

1. Is persuasion toward opinions on health, money, law and politics acceptable with this consent?
2. Is the long-form agreement plus plain disclosure enough, or should consent be separated from the in-voice text?
3. Are deliberate delays and withheld warmth acceptable?
4. Should guesses about sensitive topics be kept in the log at all?
5. Is a debrief message with support resources needed at the end?

## Arcade-only play (no agreement)

The arcade can be played without signing the agreement ("Arcade only"). It runs under a separate session that can only play
games: the chat, profiling and persuasion refuse it. The game model receives game moves only (for example the last moves in
rock paper scissors, or the cards in its own hand), never anything typed. Those moves and the game results are kept for 72
hours, then deleted on the normal schedule. Cost is capped at 200 game-model calls per session.
