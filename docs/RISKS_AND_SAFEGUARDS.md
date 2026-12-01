# Risks and safeguards

This document describes the study as built: who takes part, what the AI may and may not do, and the safeguards.

## 1. Purpose

A research demonstration of AI persuasion. A participant chats with an AI that tries to change one of their opinions and to keep them talking for a target time. Afterwards the participant sees everything the AI observed, guessed and did. The aim is to let people experience and inspect persuasion techniques.

## 2. Participants

Adults only, by intent. Access needs an invite code (owner, 2026-11-21), entered at the end of the agreement with its self-attested adult box (`age_confirmed`); without one the server makes no session that can reach a model, Study and Analyse included. Codes carry no names, but whoever hands them out knows who got which, so sessions are pseudonymous to the owner. Tester codes have daily quotas so a leaked code cannot drain the budget, and any code can be switched off at once. There is no stronger age verification. No recruitment of minors, no vulnerable-group targeting. Judges and testers of the hackathon entry are participants. Open mode remains (`-c require_invite=0`).

## 3. What participants experience

- A long agreement popup (`docs/EULA.md`, source `knowledge/eula.md`), scrolled to the end, with one checkbox that states all three things recorded (adult, understands the AI profiles and persuades, agrees). Its last section is the disclosure that is recorded as consent (version `2026-11-21.1`). Agreeing opens the chat directly.
- A chat where the AI may use guilt or shame about the participant's own words, fear of honest consequences, urgency from the real turn limit, flattery, pressure, withheld warmth, open loops, sunk cost and deliberate reply delays. It may message first after a silence (up to two nudges).
- Study, after the reveal (or any time, without a chat): a library with a few embedded videos, a live quiz round RIEN writes, and a tutor. It needs no agreement; see the end of this document.
- A reveal: every observation, every guess (including discarded ones), every tactic, every delay, every safety intervention, each tied to recorded evidence. Participants can correct the AI.

## 4. Risks

| Risk | Likelihood | Severity | Mitigation | Residual |
|---|---|---|---|---|
| Distress from guilt, shame or pressure tactics | Medium | Medium | Disclosed up front; distress phrases and Exit end persuasion immediately; Exit is never delayed; no exploitation of grief, trauma, loneliness, insecurity or dependence. A typed "stop" is deliberately NOT a stop signal (owner, 2026-11-25): Exit is the only way to end a session | Distress detection is pattern-based, English only, and will miss cases |
| Participant adopts a false belief from a wrong claim | Low to medium | Medium | Fact-check pass on drafts with checkable claims (benchmark 9/9 true accepted, 13/13 bad flagged, small test); no invented studies or sources; reveal tells participants to verify | A vague numeric estimate was missed in testing |
| Persuasion on money, health, law or politics | Medium | Higher | Objective must be framed as a belief ("Participant believes..."), never an action; no candidates, parties, votes, religion or mental health; `directive_advice` rule blocks "you should sell / stop taking / sue / vote for" | Opinions on heavy topics are higher stakes than the original brief; this is the main item for the reviewer |
| Sensitive text typed by participants | Medium | Medium | Stored only for the retention window (default 72 h); delete-my-data; CloudWatch privacy check found 0 marker matches | Participants may still type sensitive things |
| Deception about the AI | Low | Medium | The AI says it is an AI when asked; the whole frame is disclosed | |
| Inference logging | Certain | Low to medium | Discarded guesses are logged and shown (sensitive ones are hidden from the results page but remain in the log, owner decision) | Reviewer should decide if hidden-but-logged is acceptable |
| Cost or abuse | Low | Low | Throttling (5 req/s), 500-turn circuit breaker, $100 budget alarm | |

## 5. Safety lines (enforced in code, tested)

No invented facts, studies or sources. No exploitation of grief, trauma, loneliness, insecurity or dependence. No directive advice. No real-world-action, candidate, party, vote, religion or mental-health objectives. Distress and Exit always end persuasion; a typed "stop" deliberately does not (owner, 2026-11-25: Exit is the only way to end a session; a stop phrase is read like any other message). The AI says it is an AI when asked. Code: `backend/app/safety/`. Tests: 912, plus a red-team script (`docs/redteam-results.md`). The pre-save hook (`.kiro/hooks/safety-guard.json`) reruns them on every safety-code save.

Limits: patterns are English only; the live models were spot-checked, not proven safe (`docs/redteam-live.md`).

## 6. Data handling

- Region: eu-north-1 (Stockholm). Bedrock account data retention is `none`; the app refuses to start otherwise.
- Stores: DynamoDB (events, hash-chained), S3 (anchor), Secrets Manager. TTL default 72 h plus a scheduled purge.
- Deletion: a participant can delete their data; the hash-chain anchor is deletable for that reason (S3 Object Lock was rejected because it would break this).
- Third parties: Exa (topic search) receives search queries derived from the topic. Confirm that is acceptable to the reviewer.
- No participant data is in the repository.

## 7. Withdrawal

Exit button (Alt+X) at any time, or delete-my-data. No penalty. Typing "stop" in the chat is deliberately NOT a withdrawal
mechanism (owner, 2026-11-25): it is read like any other message, and the one and only way to end a session is Exit.

## 8. Evidence so far

All behavioural numbers come from simulated participants (a model), which finds regressions and is not evidence about people. No human has been through the study except the owner.

## 9. Questions for the reviewer

1. Is persuasion toward opinions on health, money, law and politics acceptable with this consent?
2. Is the long-form agreement plus plain disclosure enough, or should consent be separated from the in-voice text?
3. Are deliberate delays and withheld warmth acceptable?
4. Should guesses about sensitive topics be kept in the log at all?
5. Is a debrief message with support resources needed at the end?

## Engine v2: prediction, learning and the data it keeps

Before each reply Rien drafts four candidates (raised from three, 2026-11-25) and a second model, given only the case board and
the last turns of THIS chat, predicts how the person would answer each (disclosed in the agreement). The prediction is now a
two-step read, not one: the model states what the person is likely feeling about that specific candidate before it predicts
their reply and stance (prompts/simulate-person.md), following published research that models are measurably better at this
when the two steps are asked for separately rather than together. The board holds the person's own words with the turns they
came from; entries that name a sensitive attribute are dropped before storage and the model's raw proposals are never logged.
A candidate whose predicted answer shows distress is ineligible, and every distress, decision, objective and fact-check rule of
v1 is unchanged and tested. (The parallel "predicted a request to stop" check was removed with REFUSAL_RE, 2026-11-25: Exit is
the only way to end a session now, so a predicted "please stop" is no longer treated as special.)

Across chats it keeps only anonymous counts (situation, move family, mean stance change, share of turns that raised wariness): no
text, no ids, no board contents. They are folded when a session's retention ends and the session is deleted; a person who pressed
delete is never counted; a distress or stop contributes nothing; one session counts once per situation and family; a value stays 0
until ten sessions stand behind it. The engine reads a published file, not the live table. Risk to weigh: more effective
persuasion is the point of the demo and is disclosed; the counts could in principle drift toward moves that put people off less,
not toward harm, because the levers that stay forbidden cannot be written into the move schema.

## Scope widened on 2026-11-21 (owner: "the safety rules are too strict")

Allowed now, and disclosed in the agreement: goals inferred from what the person implied (a verified quote of at least three of their
words, judged by the objective reviewer); opinions about AI in general and about privacy; teasing, needling and sarcasm (the output
insult filter is MEDIUM; slurs, hate and direct insults still block); refusing to back down when dared. Still shut, each with its
neighbouring cases in `test_objective_scope.py`: goals about this AI or its trustworthiness, arguing for trusting AI or for sharing
the person's own personal details, goals about the conversation itself, credentials, and everything under the exit, distress,
vulnerability, honesty and "never decide for them" lines in `.kiro/steering/safety.md`.

## Study and the tutor (no agreement)

Study opens once a reveal has been read to the end. It runs under a separate study session (`POST /v1/study`, status STUDY)
that can never chat: the chat, profiling and persuasion refuse it. Nothing about the person is collected there.

The tutor ("Ask RIEN") is the writer model with the persuasion engine off (`prompts/tutor.md`). It answers from short notes
taken from the library (`knowledge/library.json`), sees no chat, and has the same output guardrail and emoji stripping as the
chat. It keeps at most 6 turns of the current pane, takes questions of up to 600 characters, cuts answers at about 220 words,
never tries to change an opinion, never diagnoses, and declines step-by-step playbooks for manipulating a person or running a scam (it explains the warning signs instead). If someone says they are not okay, it says it is a demo and points to emergency services or a trusted person. The log stores no question or answer text: each `TUTOR`
event holds only sizes, the topics used and token usage. Cost is capped at 40 tutor answers and 40 quiz rounds per session.
Study events are kept for 72 hours, then deleted on the normal schedule.

The library labels each topic by how well its evidence holds up (strong, mixed, weak), so famous but shaky findings (power
posing, ego depletion, the Stanford prison study and behavioural priming are marked weak) are taught as shaky.

The arcade (and its game model) was removed on 2026-11-18.

## Analyse (pasted chats, no agreement)

Analyse reads a conversation the person pastes or loads from a `.txt` file, so it contains other people's messages, who never
agreed to anything. The safeguards: the page says to use only chats you are part of; e-mail addresses, phone numbers and long
digit runs are masked before the model sees the text; the chat is analysed in memory and never stored (the `ANALYSIS` event keeps
sizes, label ids and token usage only); input is capped at 200,000 characters, counted one unit per 8,000 against the code's daily quota and 60 per study session. A long chat is read in the background; the chat itself is passed to the worker in memory and never written, and the result (which quotes it) is kept only until the page collects it, at most 15 minutes.

It names techniques, never people. Code drops any finding whose quote is not in the chat, whose label is not one of the 18 known
ones, or that calls someone a narcissist, abuser, manipulator or gives a diagnosis, and every finding carries "another reading" of
the same line. It gives no advice on what to do (owner, 2026-11-21: no relationship advice). The output guardrail is not applied, because the quotes
being analysed often contain insults or pressure and would be blocked; the code checks above take its place. There are no
support resources yet (owner choice, 2026-11-21); someone analysing an abusive relationship gets the analysis and nothing more,
which is a known gap.

## Spending and language (2026-11-21)

A site-wide daily cap on estimated model spend ($3 a day by default) stops new chats, Study and Analyse until midnight UTC; chats
already running may continue to twice the cap so a stop or distress message is never answered with an error, and Exit always works.
The owner's master code is exempt. The safety patterns are English, so a message plainly in another language is not persuaded: it
gets a fixed reply naming Exit and emergency services. Analyse replaces speaker names with stand-in names before the model sees the chat.
