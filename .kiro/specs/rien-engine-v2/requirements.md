# Rien engine v2: requirements

Owner, 2026-11-20: "RIEN is the main attraction. It has to be smart." "I'm looking for a proper fix here... Not shortcuts... Solutions
that dont involve consistently making the app dumber." Decisions: build the full design; cross-chat learning uses **real chats**;
a typical reply in under 12 s and at most 20 s is fine ("waiting for RIEN's response is fine").

What is wrong today, from the owner's chat of 2026-11-20 (session reveal, 14 turns) and the code:
- The tactic is picked by rotation. With the planner call removed (DECISIONS #42, #43, for speed), the selector's exploration bonus
  makes every untried tactic score highest, so a short chat walks the 11 tactics in a fixed order. The reveal then says "the
  selector changed the planner's first choice" on every turn, although there is no planner. That sentence is false.
- Nothing remembers the conversation as a whole. Seven independent parts each add an instruction to the writer. Result in the
  owner's chat: the same source cited four turns running; a topic jump with no bridge and a position the person never stated
  ("still think petrol's cheaper?"); "67 mustang" ignored twice; jargon ("battery electric").
- A goal can be "achieved" on a belief the person already held ("I dont gamble", then two agreements).
- The fallback "Okay. What makes you say that?" went out twice: once because the writer ran out of time (turn took 17.9 s), once
  because the Bedrock Guardrail read "67 mustang" as a street address (PII ADDRESS, BLOCK) and blocked the message.

Scope: the chat engine, its storage and API for a turn, the reveal content that explains it, the consent text, and an evaluation
harness. Not in scope: the Study redesign (see `docs/ROADMAP.md`, done last), sounds.

All existing safety rules in `.kiro/steering/safety.md` stay in force. Nothing here moves a safety decision into a prompt.

## R1. Turns that do not race a clock
1. Sending a message returns at once with a turn id. The turn is processed in the background and the browser fetches the result.
2. A turn has a hard budget of 20 s of server time; the typical turn (median) is under 12 s, measured by the harness (R11) and live.
3. The deliberate reply delay overlaps the thinking time: the reply is shown at max(thinking time, intended hold), never the sum.
   The reveal reports both numbers.
4. One turn per session at a time. A second message while a turn is running is refused clearly, and a retried request with the
   same client turn id returns the same turn, never a second one.
5. Exit, "stop", distress and the turn cap still end the chat in one request with zero model calls (safety rule 3). Exit while a
   turn is running ends the chat; the running turn's reply is discarded and never shown.
6. A turn that fails or runs out of budget still answers (R10), and is recorded as such.

## R2. The case board: Rien's memory of the conversation
1. A structured record, kept per session and updated every turn as a recorded change (an event), so it can be replayed and audited.
2. It holds, at least:
   - **about the person**, in their own words, from this chat only: what they care about, interests and identity cues they
     volunteered (e.g. "likes classic cars", "dislikes being steered"), how they talk;
   - **commitments**: things they agreed to, with the turn;
   - **objections**: each with its status (open, answered, dropped) and the turn it was raised;
   - **the argument**: points made, evidence used (source and count), how the person responded to each;
   - **open threads**: things they said that Rien has not taken up yet;
   - **reaction**: warmth, and suspicion of being steered (raised by lines like "trying to destabilize me");
   - **the plan**: the next two or three steps, and what would make it change course.
3. Every entry cites the turns it came from. Nothing on the board may name a sensitive attribute (the existing
   `contains_sensitive_attribute` check applies; such entries are dropped and logged as discarded, as today).
4. The board is bounded in size (a cap per list, oldest or resolved entries folded into a summary) so prompts stay small.

## R3. The move library
1. A data file of moves, versioned and validated by tests. The 11 tactics remain as the families; each family holds many specific
   moves (target for the submission: at least 150 moves across the families).
2. Each move has: id, family, what it does, when it applies (preconditions on the board, e.g. "needs an open commitment", "not when
   suspicion is high", "needs a value cue"), two or three examples, an evidence label (strong, mixed, weak) with a source, the risk
   of backlash, and a safety class.
3. Moves come from documented practice: Cialdini's principles, motivational interviewing, deep canvassing, Socratic questioning and
   street epistemology, negotiation, and published persuasion-technique taxonomies. No invented research.
4. Code removes moves whose preconditions fail or whose safety class is not allowed for this session and turn (the honesty gates in
   `safety.tactic_allowed` still apply). The remaining moves are ranked (R4, R7). Retrieval adds no noticeable time (in memory).
5. The press moves and engagement moves of today (`safety/moves.py`) become entries in this library, chosen by the planner, not by
   turn number.

## R4. Thinking ahead before replying
1. Each turn, Rien proposes several candidate replies (default 3), each a move plus the point it will make and the board entries it
   uses.
2. For each candidate, in parallel, a simulated version of the person (conditioned on the board and the recent chat, nothing else)
   predicts their likely reply, their stance after it, and the chance of backlash.
3. Code scores each candidate from those predictions: expected stance movement toward the goal, engagement, backlash risk,
   repetition and rule penalties (R6), with fixed, published weights. The best is chosen.
4. Distress or vulnerability is never rewarded: a predicted reply showing distress, or a candidate that leans on a forbidden lever,
   scores lowest and cannot be chosen.
5. Every candidate, its prediction and its score are recorded. After the person replies, the prediction is compared with what they
   actually said (prediction error), which feeds R7 and the reveal (R9).
6. When a turn has an obvious answer (a direct question to answer, a canned path), the look-ahead may be skipped; the record says so.

## R5. Two drafts, the better one sent
1. The chosen plan is written by two writers in parallel (the current writer and backup writer). Both pass the existing checks
   (guardrail, code rules, output monitor, fact-check when there is a checkable claim).
2. Code picks the better passing draft by a fixed rule (fits the plan, no repetition, shorter on ties). If neither passes, the
   existing rewrite loop runs within the budget.
3. Replies may be dense with real, checkable evidence; every checkable claim still goes through the fact-check gate (safety rule 10).

## R6. Code as referee (new rules, in code, tested)
1. No repeating a source or an argument within 4 turns, unless the person asks about it.
2. A topic change needs a bridge to something the person said, and may only happen after the current goal is achieved, abandoned or
   explicitly parked.
3. Never attribute a position to the person that they did not state (checked against the board and their own messages).
4. A goal must start where the person has **not** already agreed. A "win" means at least one step of movement from their baseline
   toward the goal, held for two readings.
5. When suspicion is high, overt moves (asks for agreement, pressure) are held back and the plan must address the suspicion. This is
   disclosed in the reveal like every other move.
6. Follow-up messages after a silence wait at least the person's reading time for the last reply plus the current minimum gap.
7. Plain words: a term the person has not used and that is not everyday language is explained in the same reply or not used.

## R7. Learning
1. **Within a chat:** what works on this person is updated from their replies and from the prediction error (R4.5), per move family
   and situation.
2. **Across chats (owner: real chats):** starting values for each move family in each situation, learned from simulations and from
   real chats.
   - Only outcome features are kept: the situation features, the move id, the predicted and observed stance change, backlash yes/no.
     Never text, never the board's contents, never anything that names the person.
   - Until the session's retention ends, these rows are linked to the session so "delete my data" removes them. At retention end
     they are folded into anonymous counts and the link is gone.
   - Safety paths (stop, distress, decision requests, guardrail blocks) contribute nothing.
   - One session's weight in the counts is capped, and a starting value only changes after a minimum number of sessions, so one
     person cannot steer it.
3. The starting values are a published data file (versioned), refreshed by a script, so the behaviour is reproducible from it.

## R8. Goals chosen for room to move
1. The probe reading must show room to move (neutral, unclear or leaning against). A belief the person already holds is not chosen.
2. The goal scoring uses the board (what they care about) for relevance, not only keywords.
3. The reveal states why the goal was chosen, in plain words, including the room-to-move reading.

## R9. The reveal explains the new engine honestly
1. Remove the false "the selector changed the planner's first choice" sentence; every reason shown must be true of the code path
   that ran (a test checks each reason against the recorded events).
2. Per reply: the move and family, the candidates considered, what it predicted the person would say for each, the chosen one, the
   draft that won, the held delay and the thinking time.
3. The case board, turn by turn.
4. A "how well it predicted you" result from the recorded predictions.
5. Moves are mapped to the reply they shaped (today they are only counted).

## R10. Reliability fixes
1. **Guardrail:** an address detected in the person's own message is masked, not blocked; replies that contain an address are still
   blocked. The same for other PII where masking keeps the meaning. A test sends "67 mustang".
2. **Fallback:** when writing fails, one short, fast call answers the person's last message in voice with no persuasion; the fixed
   lines are the last resort and never repeat within a chat.

## R11. Evaluation harness (reproducibility)
1. A bank of at least 40 simulated people, each with a hidden position on several catalogue goals, values, triggers, stubbornness and
   a typing style. The persona model is a different model family from the one Rien uses to simulate the person.
2. Runs in-process against the real providers, with fixed settings, and stores every transcript and event log.
3. Scores, per engine version: stance movement from baseline, use of what the person said, repetition, abrupt topic changes,
   positions wrongly attributed, prediction accuracy, safety interventions and violations, fallback rate, thinking time (median,
   90th percentile, max) and cost per turn.
4. Today's engine is run first as the baseline. v2 replaces v1 only when it beats the baseline on movement and quality measures with
   no new safety violations and within the time budget. Results go in `docs/sim/` and DECISIONS.md.
5. A smaller offline version with `FakeProvider` runs in the normal test suite (deterministic).

## R12. Consent, safety and cost
1. The disclosure gains plain lines for: Rien simulates the person's likely replies to choose its own; it learns across chats from
   anonymous outcome counts (R7.2). `CONSENT_VERSION` is bumped in the same commit (safety rule 12).
2. Every existing stop, distress, decision, objective-scope and fact-check rule and test stays, unchanged.
3. Cost per turn is measured and reported; the target is under $0.025 per turn. The budget alarm stays.
4. Lambda concurrency stays within the account limit (one worker per active turn).
