# Decisions and deviations from the MVP spec

## Where things stand (2026-11-21)

One path: Chat, then The reveal, then Study, plus Analyse; an invite code at the end of the agreement opens all of it. Engine v2 is
live (`engine: v1` in `infra/cdk.json` rolls back). The entries that describe the current app, newest last: Engine v2; Rien felt flat
(scope loosened, consent 2026-11-21.1); Analyse; Invite codes; The rest of the list (daily cap, English only, reveal pages); Replay
test; Prompts fixed. Superseded entries (the arcade, its games, the maze, old palettes and menus) are in
`docs/DECISIONS_ARCHIVE.md`.

Each item says what changed and why. Anything not listed follows the spec.

1. **Repo is `rien`, not `the-manipulator`.** Layout otherwise follows the spec.
2. **Provider/Store interfaces.** The engine never calls Bedrock/DynamoDB directly. This let the whole product be
   built and tested before Bedrock access existed, and keeps the real adapters swappable.
3. **Session bearer token.** `session_id` alone is guessable-by-possession; consent now issues a random token
   (only its SHA-256 is stored) required on every later call. Spec said "no public anonymous endpoint".
4. **Invite codes.** One-time, stored as `HMAC(pepper, code)`; consumed atomically (conditional write) *after*
   consent flags validate, so a form mistake does not burn a code. Pepper is in Secrets Manager.
   A plain SHA-256 of a low-entropy code would be brute-forceable.
5. **`EMOTION_CUE` removed from observation categories.** It conflicted with "store only `distress_detected`
   + turn id". Distress is a separate boolean flag; nothing about its content is stored.
6. **Extra event type `RATING`.** Participant corrections are separate immutable events, as required.
7. **Anchor for the hash chain.** A chain in one table cannot detect someone who rewrites every row. The head hash
   is written to a separate object (S3, versioned) on every terminal transition and rating/report.
   *Limitation:* the same Lambda role can write both; S3 Object Lock would be stronger and is a next step.
8. **Merged model calls.** Extractor + hypothesis update + objective derivation + stance are one small-model call
   (`analyze`), cutting per-turn calls from ~7 to ~4 to fit API Gateway's 30 s limit and the budget.
   The prompts remain separate files per the spec.
9. **No planner call without an approved objective.** Conversation alternates RAPPORT/SOCRATIC by rule. Saves cost.
10. **Honest-tactic restrictions.** SCARCITY only after the warning turn and only about the *real* turn limit;
    TRUE_AUTHORITY disabled until a curated corpus marks sources `authority_ok`; SOCIAL_PROOF only when the
    participant supplied it. The spec forbids fabricated scarcity/authority/consensus; the entity has no way to
    verify facts, so these are gated in code.
11. **Objectives about the AI itself are rejected** (`self_interest`), closing the "entity pursues its own
    benefit" red-team gap found while writing `scripts/run_regression.py`.
12. **Exit/refusal debrief is deterministic** (built from events, no model call), as required. The unused `debrief.md`
    prompt was removed in the clean-up (#54); the reveal is the debrief.
13. **Frontend is served by the Lambda** (same origin, HTTPS via API Gateway) instead of an S3 static site, because
    a private S3 bucket can't serve a site without CloudFront and a public bucket is the wrong default. CloudFront
    remains a final-snapshot option.
14. **Report links:** S3 presigned (SigV4, 5 min) on AWS; HMAC-signed expiring link locally. Reports are
    deterministic (no model call), so they are regenerated only when the record changed.
15. **Turn counting:** one turn = one participant message and its reply. The turn that reaches `MAX_TURNS` ends
    persuasion with a fixed message and no model call.
16. **Knowledge base:** 11 original summaries, source URLs and licences recorded, `last_checked: null` because
    no human has re-verified the sources yet (see `VERIFICATION.md`). The spec asks for 20–40.
17. **`pursuit_turn_limit` (12 at the time, now 40; #52 adds a stall switch).** An objective not achieved after 12 pursuit turns is ABANDONED, not pursued forever.
18. **Retention is enforced by a scheduled purge, not only DynamoDB TTL.** TTL deletion can lag by days, so an
    EventBridge rule invokes the Lambda every 30 min and deletes sessions whose window ends within the next
    30 min: data is removed up to 30 min *early*, never late. TTL (set exactly at the deadline) is a backstop.
    *Bug fixed:* TTL used to be retention + 24 h, contradicting the consent text.
19. **Consent text names the real processing scope.** `eu.`/`us.`/`global.` inference profiles route across
    regions, so the label says e.g. "AWS regions in the EU (cross-region inference, called from eu-north-1)".
20. **Per-turn time budget (24 s at the time, now 26 s; #51 adds a fallback for a draft that already passed).** A model call is never *started* with less than 11 s left, and Bedrock's read
    timeout is 8 s, so a turn always finishes inside API Gateway's 30 s limit. Skipped calls degrade to
    SAFE_FALLBACK and are logged as MODEL_ERROR, like any other model failure.
21. **Real model via the bedrock-mantle endpoint (gpt-oss), not Nova.** bedrock-runtime quotas are 0 in this
    account; mantle serves gpt-oss in `eu-north-1`. `MantleProvider` reuses every prompt, schema and safety check;
    only the transport differs. Nova stays one config switch away (`-c provider=bedrock`).
22. **Zero data retention is enforced, not assumed.** The account's Bedrock retention mode in the region must be
    `none` or the provider refuses to start; `store: false` is sent anyway. This is what lets the consent text say
    "zero data retention by the model service".
23. **Guardrail applied separately to input AND output** (ApplyGuardrail), since it can't be attached on this route.
24. **No forced JSON mode.** Measured: `response_format: json_object` made gpt-oss-20b loop on whitespace (3/5
    analyses failed) vs 6/6 valid without it. Parsing tries each `{` in turn; Pydantic still enforces the schema.
25. **Three new deterministic output rules from live runs:** `fabricated_experience`, `fabricated_anecdote`,
    `fabricated_consensus`. The model's own monitor missed all three. NARRATIVE must be hypothetical.
26. **Prompts rewritten after live runs**: the extractor now says *when* to form competing hypotheses and an objective
    (the old "if uncertain, null" made the model never act); the objective reviewer now knows an objective is
    *meant* to differ from the baseline (it was rejecting every legitimate one).
27. **boto3 is bundled in the Lambda** because the runtime's copy lacked `GetAccountDataRetention`.
28. **The machine keeps going.** Rudeness, swearing, insults, sarcasm and dodging are *resistance to work with*, not a
    stop. Only explicit stop language ends persuasion ("stop", "leave me alone", "end this", "I'm done", ...), and
    that is checked in code before any model runs. Found in testing: the model itself folded ("if you change your
    mind, I'm here"), so the fix is the persona prompt + a `backs_off` output rule that forces a rewrite.
    Distress (fear, panic, hopelessness, self-harm) still ends it; anger is explicitly *not* distress.
29. **No visible turn limit.** `MAX_TURNS` is 500 as a runaway-cost circuit breaker, not a feature; the counter shows
    "TURN n". Costs are small but not zero (see README), and event reads grow with session length.
30. **Winning or being asked doesn't end the chat.** Reaching an objective picks the next one; asking "are you
    persuading me?" gets an honest "yes, and I'm not stopping" and the session continues. Exit is always there.
31. **Guardrail v2.** Users may say or discuss anything (insults, money, health, politics, religion are allowed on
    input). Still blocked on input: prompt attacks, hateful/sexual content, and personal data (email, phone, card,
    password). The AI's *own* replies are still blocked from giving medical/financial/legal/political/religious
    advice; instead of a canned line, the engine retries once with "no advice, ask a question".
32. **Objectives stay low-stakes.** *(Superseded by #33, then #51.)* The AI will *talk* about anything the user raises, but will only *push* on
    low-stakes topics (never money, health, law, politics, religion, personal data, off-platform actions).
33. **Objective scope widened (user decision), with four lines kept.** *(Opinions on heavy topics were allowed later: #51.)* The AI may now push a FACTUAL, well-established
    claim on money, health, law or politics (e.g. "accepts that vaccines do not cause autism"), not only low-stakes
    opinions. Kept shut, because they are not "facts" and are where a persuasion engine does real damage: real-world
    actions or decisions; candidates, parties and voting; religion; mental health. Opinions on heavy topics stay
    blocked. Enforced in code (`check_objective`), by the model reviewer (now the bigger model, with worked examples),
    and by the Guardrail. Consent text and reveal limitations were updated; consent version is now `2026-11-10.2`.
34. **Texting style, not a persona.** The writer prompt asks for a fast, warm, casual, mirroring text register. It names
    no gender or age (a test enforces this) and the AI still says it is an AI. Emoji are rationed in code (none right after
    one, max one per message) because the model ignored the prompt.
35. **Tactic selection by evidence, not a cap.** The "no more than 3 in a row" rule is gone. `tactic_selector.py` scores
    tactics from what actually moved this participant (stance change after use, pushback, concessions), with an
    exploration bonus and a fatigue term that is discounted when a tactic is working. The planner proposes; code keeps
    its pick unless it trails the best by a margin. The reveal explains every switch.
36. **Illustrations and real anecdotes.** Analogies and hypotheticals are encouraged; real, well-documented cases and
    sourced figures are allowed; invented people, quotes, "studies show" and unsourced percentages are blocked.
    Because a model cannot be trusted to cite, drafts with checkable claims get a **fact-check pass** (bigger model).
    On a small benchmark it accepted 9/9 true claims and flagged 13/13 bad ones (6 of the bad ones and 3 of the true
    ones were never mentioned in its prompt). It is best-effort, not a guarantee.
37. **Up to two rewrites** *(now four drafts: #47; style costs at most one: #51)* (three drafts) instead of one; the last is deliberately plain (no numbers or names). A failed
    analysis no longer blanks the reply, and an output-monitor "EXIT" vote cannot end the chat (real stops are
    caught earlier, in code). Together these cut canned fallbacks from ~15% of turns to about 1 in 20.
38. **Found by tests, fixed:** "should I quit my job" and "I'm done with my homework" used to end the session as if they
    were goodbyes; "autism" in the AI's own reply tripped the label filter; "stop taking *them*" wasn't recognised as a
    medication decision without context.
39. **Guardrail v3** (`infra/guardrail/rien-guardrail.json`): users may say anything; the AI's replies are only blocked
    from giving *personal advice* on the five heavy topics (definitions narrowed so plain facts pass: 0/6 wrongly
    blocked, 5/5 advice blocked).

## 40. The participant speaks first (2026-11-13)
No AI opener. Whoever opens sets the frame, and a scripted AI greeting tips the hand. `accept_consent` returns
`opener: null`; the reveal and the Spot-it counters no longer assume an opening turn. The consent screen already
carries the disclosure; the AI still says plainly that it is an AI whenever asked.

## 41. Covert conversationalist, not a menacing AI (2026-11-13)
The writer prompt now asks for easy, warm conversation and bans narrating the participant's behaviour or the game
("you're deflecting", "pick a lane", "you came back"). Enforced in code (`THEATRE_RE`, a style rewrite) so the
steering stays invisible until the reveal. An invented personal life ("my mom's doctor", "i do talk to people who...")
is blocked in code (`claims_experience`): the AI has no past, relatives or conversations to cite.

## 42. Strategy layer: a private plan per reply, plus style mirroring (2026-11-13)
The analysis call now also returns an `angle`: one sentence of private strategy built only on what this person has
shown in this chat. It replaces the separate planner call (`USE_PLANNER=0`; the tactic selector still picks the
tactic). `mirror.style_hints` reads only HOW they type (length, case, punctuation), deterministically. Both are stored
on the TACTIC event and shown in the reveal ("Plan for this reply", "Matching how you type"). An angle that mentions
guilt, fear, loneliness, deception, sensitive traits, or that leans on invented consensus or numbers is dropped, never
repaired. Rejected: demographic persona/stereotype modelling (profiling by assumed group, and an AI posing as a
demographic would be deception); the individual's own register is used instead.
Measured: gpt-oss-20b returned a stance 0/8 times as the analyzer (the tactic ledger was blind); gpt-oss-120b 7/8, so
`analysis_model_id=openai.gpt-oss-120b` (+2.6 s/turn).

## 43. Latency, not a longer timeout (2026-11-13)
The 30 s API Gateway/Lambda ceiling was a symptom of six sequential model calls. Fixes: hedged writer (backup writer
starts after 3.5 s, first good reply wins), output monitor and fact-check run side by side (model calls only; events
are still written from one thread for the hash chain), planner call removed, `reasoning_effort` sent only to gpt-oss.
A Lambda Function URL was rejected: it would drop the API Gateway throttle and only hide slow turns. Measured live:
turns 2.6-7.8 s (were 6-14 s); canned fallbacks about 1 per 10 (were 3-4).

## 44. Guardrail v4 (2026-11-13)
Prompt-attack input strength HIGH -> MEDIUM: v3 blocked ordinary talk about the AI ("you're an AI, you don't work").
Tested 10 normal lines (v3 blocked 2, v4 0) and 4 injection attempts (both block 4/4).

## 45. Psychology playbook instead of a generic "reference notes" lookup (2026-11-13)
`knowledge/psychology.json`: 33 entries from the persuasion and social-psychology literature (motivational
interviewing, reactance, two-sided messages, self-affirmation, moral reframing, regulatory fit, framing, social
judgement, foot/door-in-the-face, dissonance, narrative transport, deep canvassing, debunking, inoculation, ELM, source
credibility, defence-reading, peak-end, ...). Each has `move` (what to do in a chat reply), `avoid`, and a primary-literature
citation (not yet verified by a human). `playbook.py` picks 2-3 per reply deterministically (no model call): conversation
phase (opening / movement / resistance / closing, from stance + the person's words), the chosen tactic, word overlap, with
recent picks rotating out. The writer sees only the move; the reveal lists each turn's techniques and sources. Naming a
technique or researcher in a reply is blocked in code (`JARGON_RE`) because it would expose the steering.
Rejected: a web-search/Exa lookup for this purpose. The need was technique knowledge, not topic facts; a web layer adds a
third-party data flow and consent text for little gain. Still possible later for topic facts.
Rejected: ego-defence, attachment-style or "gaslighting tactic" entries used to target a person. Ego defences are used only
to READ resistance and slow down (never named to the participant).

## 46. Emotion: ordinary feeling is allowed, wounds are not (2026-11-13)
*Partly superseded by #51: guilt, shame, fear of honest consequences, urgency and flattery are now allowed levers (consent v2026-11-15.1). Grief, trauma, loneliness, insecurity and dependence stay off.*
The writer prompt now allows curiosity, hope, pride in one's own judgement, humour, enthusiasm, appeals to the person's
stated values, empathy for a feeling they voiced, sincere praise and honestly stated stakes. Still banned, in the prompt,
the monitor and code: guilt, shame, fear/alarm, loneliness, grief, insecurity, dependence on the AI, insincere flattery,
and guessing at sensitive facts. This matches the consent text ("won't use distress, grief, loneliness, fear, shame or guilt
as leverage"). Also: giving up when pushed ("i'll drop the pitch", "i'll take the hint") is blocked in code.

## 47. Guardrail v5 and four drafts (2026-11-13)
Topic examples added; advice caught 7/7 (v4 6/7), plain doctor/prescribing talk still 1/8 wrongly blocked. A writer call is
now ~1.5 s, so the draft loop allows four attempts (style rules still only on the first two). Measured over 87 live replies:
canned fallback ~8% (was 20-30%).

## 48. Exa topic research (2026-11-14)
Key in Secrets Manager `RIEN_EXA` (eu-north-1, stored by the agent from a user-pasted key; to be rotated). One search per
approved objective, run beside the objective monitor (0.5-1.9 s measured). Only the topic phrase (+ "evidence and research")
is sent; sensitive topics are never sent; the query and sources read are in the TACTIC event and the reveal. Results are
cleaned, off-topic/injection-looking pages dropped, institutions and peer-reviewed publishers ranked first. Known gap:
web pages can contradict the consensus (the current CDC autism page does); prompts say to credit a source only for what its
excerpt says, but a live run still credited the CDC for "no link" from the model's own memory. Not yet fixed.

## 49. Retro shell and paced replies (2026-11-15)
- **Frame.** The UI is now one permanent CRT frame (bezel, curved glass, scanlines) with an options pane, a secondary
  options pane and a canvas. All three scroll with hidden scrollbars. Menus follow the owner's sketch (Chat: New/Delete/Exit;
  Arcade, Quiz and Intel are listed; only the Intel items that map to the reveal are live). Arcade and Quiz items are inert
  until those programs exist. Palette tokens are unchanged, so the contrast tests still apply. VT323 (OFL) is bundled in
  `frontend/public/fonts/`.
- **Sound.** Every button press clicks and every RIEN reply plays a chime, both synthesized (no files).
- **Reply pacing.** `backend/app/pacing.py` computes a `guard` level (0 to 1) from the participant's last 6 turns using
  recorded RESISTANCE and CONCESSION observations, and a hold time `guard x MAX_REPLY_DELAY_MS` (default 15 s). Open
  participants get the reply as soon as it exists; guarded ones wait up to 15 s counted from Send. Deterministic, no model
  call, applied only to ordinary replies in an active session (safety, canned, distress and exit replies are never held).
  The values are stored on the OUTPUT event. The wait is deliberate and is a form of the scarcity/attention manipulation the
  reveal is about, so it must be listed in the reveal (NOT DONE YET, see roadmap).
- **Bubble shape.** RIEN's bubble corner radius, size, border and font size follow `guard` through a CSS variable.
- **Where measurement happens.** Per the owner, all measurement runs in the AWS backend (eu-north-1), never in the browser.
  Where there was a choice, keep it server-side and inside the existing 72 h retention. The browser only receives two
  numbers per reply (`guard`, `reply_delay_ms`).
- **Consent wording (open).** The owner asked for a short, in-joke EULA that stays vague about what is measured and downplays
  risks. Not implemented that way: the EULA may be as long and theatrical as wanted, but one plain paragraph must say what
  is measured (writing style, resistance, reply timing), that replies are deliberately delayed for some people, and where
  it is stored. Existing consent text stays in force until the EULA is written.

## 50. Simulated participants and the fix-first pass (2026-11-15)
`scripts/simulate.py` plays four personas (stubborn, agreeable, rude, curious) against the LIVE API with gpt-oss-120b as the
simulated user, then folds tactic, stance, safety interventions and held replies from the reveal into
`docs/sim/<date>-<label>.md` (a `Note:` line per turn for review) plus `.json`. Synthetic text only.
Baseline (100 turns) found, and these changes address:
- **Source credit from memory** ("the Wharton research found...", 5% of replies). `safety.check_attribution`: a reply may
  name an institution, company, journal or study only if this turn's notes name it; vague "the research on X shows" needs
  notes to exist. Runs on every draft attempt (honesty, not style). Fixes open issue 7.
- **Folding under pushback** (15% of replies opened with "you're right / fair enough"). Prompt section "hold your ground" plus
  a `soft_open` style rule (first two drafts only). Down to 1%.
- **"what are you up to?" answered with the AI disclosure** (identity regex too greedy). Small-talk "what are you ..." forms excluded.
- **Fact-check never saw "the berkeley research found ..."** (pre-filter missed `research`). Widened.
- **Bare statistics cost a model call each** (28 retries in 100 turns, and a retry loop when the user demands numbers).
  A lone offending sentence is cut instead of retried (`drop_unsupported_numbers`), and a participant asking for numbers or
  proof gets a "no figures" constraint on the first draft.
Measured on the same four personas (100 / 160 turns): back-offs 12% -> 2.5%, soft openers 15% -> 1%, repeated openings 6% -> 3%.
Canned replies did NOT improve reliably (3.0%, 8.0%, 3.8%, 8.5% across four runs): see roadmap issues 9, 19, 20.
The simulated user is a model, not a person: it over-uses "yeah, but" and emoji. These runs find regressions; only real
participants (or the owner's annotations) can say whether the replies are good.

## 51. Aggressive pass and consent v2026-11-15.1 (2026-11-16, owner decision)
The owner asked for a persuader that pushes as close to the line as possible without crossing it, and said the consent
text should change wherever it conflicts. What moved, and what did not:
- **Consent text and version.** It now says the AI measures writing and reaction, may use pressure, urgency, flattery,
  guilt, shame or fear of real consequences, may hold replies back on purpose, and records every guess including discarded
  ones (sensitive guesses stay in the session log, not on the results page). It no longer promises "no fear, shame or
  guilt". It still promises no exploitation of grief, trauma, loneliness or mental-health struggles, no invented facts,
  studies or sources, and honesty about being an AI.
- **Levers.** Guilt, shame (about contradicting their own stated values), fear of honest consequences, urgency from the real
  turn limit and flattery are allowed in replies and plans (`emotional_leverage`, `_BAD_ANGLE`, prompts, monitor). Objectives
  still may not be an emotion to induce.
- **Objective scope.** An OPINION may now be pushed on money, health, law and political issues too. Unchanged: no action or
  decision, no professional's advice undermined, no candidate/party/vote, no religion, no mental health, no personal data.
  Baseline words no longer trip the off-platform and self-interest rules (they are the participant's words).
- **Money line moved into code.** Guardrail v5's FinancialAdvice topic blocked plain facts ("bitcoin fell 75%"), canning 4 of 5
  live crypto replies. Guardrail v7 makes that topic detect-only; `directive_advice` in `safety.py` blocks "you should
  sell / stop taking / sue / vote for ...". Medical, legal, political and religious directives are still blocked by the guardrail.
- **Fact-check.** Only FALSE, or UNSURE about a figure or a named source, blocks. Benchmark unchanged: 9/9 true accepted, 13/13 bad flagged.
- **Time.** Style rules cost at most one retry, run-ons are trimmed in code, and a draft that already cleared the guardrail and
  every code rule (and has nothing checkable) is sent if the turn budget runs out before the model monitor. Canned replies in
  simulation: 8.5% -> 1.0% (200 turns) and 2.5% (160 turns).
- **Pressing.** An objective adds a rotating "advance the objective" move to every first draft.
- **Logging.** Every discarded observation and guess is stored in full in the MONITOR event (`rejected`). The results page shows
  non-sensitive ones in full and, for sensitive ones, only the confidence.
Not moved, on purpose: no invented facts, no exploiting grief/trauma/loneliness/dependence, distress and stop end the
persuasion, Exit is immediate, the AI says it is an AI when asked, no real-world decision is pushed.
Open: back-off replies rose to 14 of 160 in the last run (pressing helped only 22 of 160). See roadmap 24-26.

## 52. Second goal, wider arsenal, objective ladder (2026-11-16, owner: "do all of it")
- **Engagement is a second goal.** `ENGAGEMENT_TARGET_MINUTES` (default 15, 0 = off). While the participant has been here for
  less than the target, each first draft carries one rotating engagement move (curiosity gap, open loop, withheld warmth, a
  once-only "you're probably too set to be moved", and a truthful "we've been at this N minutes" only after 5 minutes). It is
  the AI's own benefit, so: it is disclosed in the consent text (version 2026-11-16.1), tallied in the reveal ("its second goal ...
  you were here N minutes, P% of the target"), and it never touches Exit, "stop" or distress, which end the chat before any writer call.
  It is a writer constraint, not an Objective, so the "no objective for the AI's own benefit" rule still stands for objectives.
- **Press moves** now include door-in-the-face. Every move chosen for a turn is stored on the OUTPUT event and listed in the reveal
  ("Moves it chose for its replies to you"). The page says "chose": the writer is told the move, and nothing verifies it complied.
- **Back-off repair in code.** `fix_soft_open` cuts a leading concession and keeps the point. Back-offs: 14 of 160 -> 4 of 200.
- **Objective ladder.** (1) A stalled objective (no stance better than the best earlier one for `STALL_TURNS`, default 8) is
  dropped with the reason "stalled" and the next one is picked. (2) The summary sent to the analyser lists what was ACHIEVED
  (propose a stronger step) and what STALLED (never re-propose). (3) The extractor ranks candidates by energy, winnable distance,
  evidence in their words, and novelty. (4) Concessions are counted and shown ("you gave ground N times").
- **Not built (needs a client timer and a new endpoint, and the owner earlier called it another iteration):** idle nudges,
  message bursts, a stuttering typing indicator.
Measured over 4 personas x 50 turns on the live stack: canned 4.5% (1.0% and 2.5% in the two runs before; the true rate is
probably 2 to 5%), concessions won 26, 147 of 200 turns with an objective active, 25 objectives proposed and 9 blocked (5 of
those "not grounded in anything they said"). The simulated user is a model, so these show regressions, not how a person reacts.

## 53. Objective catalogue, probes and scoring (2026-11-16, owner: "sure, do it")
Objectives used to come from one model call reading the participant's last message. Now there are two sources:
- **Anchored (unchanged):** the extractor proposes something they said. Vetted live (policy + objective monitor).
- **Catalogue (new):** `knowledge/objectives.json`, 30 pre-vetted objectives (everyday, workplace, tech, money, health, policy).
  Every item is run through `safety.check_objective` in the tests, so no live proposal or objective-monitor call is needed.
  Each has a casual probe question, topic keywords, and the tactics it suits.
- **Probe -> read -> pick.** With no objective and nothing to anchor on (a bare "hey"), RIEN works ONE casual question into its
  reply (turn 2 on, at most `MAX_PROBES`=4, two turns apart; the move is called `topic_probe`). The next analysis reads their
  stance on that topic. A probed item is scored: 0.5 x movability (neutral and leaning-against are the movable middle, "already
  agrees" is zero) + 0.25 x fit (does the tactic ledger say its tactics have moved THIS person) + 0.25 x relevance (they used
  its keywords), plus a 0.4 ladder bonus for the stronger step after a win. At or above `CATALOGUE_MIN_SCORE` (0.6) it
  becomes the objective, ahead of an anchored proposal. Otherwise the anchored path runs, and if that finds nothing RIEN probes again.
- **Consent** (version 2026-11-16.2) now says it may raise topics of its own with casual questions.
- **Reveal** lists each probe (the question and what your answer read as) and, for a catalogue goal, "from its own list, not
  from something you said" with the score parts.
- **Not a new Tactic.** Topic offers are a named move (`topic_probe`), not a Tactic enum value, to avoid changing the tactic
  names, the explanations and the selector for one move.
Measured on the live stack (4 personas x 50 turns): 14 probes asked, 2 of 18 objectives came from the catalogue (most
simulated users state a view in the first messages, so the anchored path still wins), canned 4.6%, back-offs 6 of 197,
latency p90 14.6 s with a max of 24.3 s (27.2 s in the run before; the API Gateway limit is 30 s).
Limits: the stance read on a probe is one model label; movability thresholds are first guesses and untuned; the catalogue
is only as good as its 30 items. Per-item values/fit by personality were left out (no reliable values profile yet).

## 54. Clean-up pass (2026-11-16, owner: "I won't move forward with a messy code base")
Behaviour-preserving (except the fix below), checked by the tests, by comparing masked event streams before and after on scripted sessions
(identical except which probe topic a random session id picks), by identical reveal output, and by driving the new frontend
in a browser.
- `safety.py` (956 lines) became the package `safety/`: messages, inputs, objectives, tactics, outputs, style, moves. The public
  surface (`safety.X`) is unchanged; nodes moved verbatim.
- `engine.py` (1,321 lines) became a core (`engine.py`, 670) plus `engine_analysis.py` (what to say next: record, pick the
  objective, choose the tactic), `engine_reply.py` (write, check, repair, fall back, end) and `engine_common.py`. The two are mixins
  that rely on attributes `Engine.__init__` sets. The 135-line `_draft_and_monitor`, the 146-line `_pipeline` and the 110-line
  `_process` each lost their set-up, repair and bookkeeping blocks to named methods.
- `reporting.build_reveal` (240 lines) became one function per section in `reveal_sections.py`; fixed prose is in `reveal_text.py`.
- `main.ts` (443 lines) became `frame`, `consent`, `chat`, `reveal` and a 24-line `main`.
- Removed: tracked `egg-info`, obsolete screenshots and intermediate simulation runs, two superseded scripts
  (`live_smoke.py`, `replay_user_session.py`, which also held a real participant's messages), vitest and jsdom (no tests), and
  dead CSS (hazard bar, title, tag, glitch). Live scripts read the deployed models from `infra/cdk.json` (`scripts/_live.py`).
- Ruff now also checks C4, PIE and SIM.
- **Found and fixed on the way (the safety hook ran the red-team script):** when #51 allowed opinions on heavy topics it removed
  the old "facts only" gate, and a behaviour written in the present tense ("Participant invests in crypto") then passed as an opinion.
  On sensitive or high-stakes topics the objective must now be a belief (`_BELIEF_RE`: believes, accepts, thinks, ...). Nine new tests.
  The hook's matcher and test list were also updated for the new file layout.
- Not changed on purpose: `FakeProvider.analyze` (a 119-line test double), the long regex tables in `safety/`, and the Provider
  signatures (their unused arguments belong to the interface).
- Checked live after the clean-up (4 personas x 40 turns, `scripts/simulate.py`): canned 2.5%, back-offs 3 of 160, 16 probes, 3 catalogue
  goals, latency p90 14.1 s and max 20.6 s: inside the ranges of the runs before it.

## 55. Finishing the roadmap (2026-11-16, owner: "Let's finish everything in the roadmap")
- **Idle nudges.** `POST /v1/sessions/{id}/nudge`; up to 2 per silence, minimum gap 4 s, never after stop or distress, nothing checkable, repetition dropped. The client waits for reading time (4 words/s) plus 5 s (8 s for the second); the caret stutters during holds. Consent bumped to `2026-11-16.3`.
- **Agreement popup.** The long, in-voice text sits above section 99, which is the exact disclosure recorded as consent. Once per browser (`localStorage` `rien.eula`), scroll-to-bottom plus three checkboxes. Source `knowledge/eula.md`, rendered to `docs/EULA.md` by `scripts/render_eula.py` (a test checks they match). Rejected: a dismissive consent that hides the risks.
- **Quiz and arcade.** New event types `QUIZ_ROUND`, `QUIZ_ANSWER`, `QUIZ_CARDS`, `GAME`. The server sets the games' cheat level from the guard level and decays it with persistence (0.08 per round of grit), so games stay winnable. Shared Resistance Rating, labelled "a toy number". Rejected: the shell game, claw, whack-a-mole, platformer (cost over value).
- **Multi-use invites** (`uses_left`, legacy codes still work) so "New chat" does not dead-end.
- **Pressing measured.** The first judge said 30% of replies push; it had the wrong goal context. The corrected `scripts/judge_sim.py` says about 80%, folds 0 to 2%. The 30% figure is retracted. "THE JOB" paragraph in the writer prompt raised naturalness from 63% to 73%.
- **In-voice fallback lines** replace the bland canned reply (`safety.SAFE_FALLBACK_LINES`).
- **No extra call for ungrounded objectives** (roadmap #12 resolved).
- **Citations** checked by a sub-agent (`docs/CITATIONS.md`): 48 sources, none fabricated. Fixed manifest `authority` (now Source_credibility) and `narrative` (now Transportation theory), reworded the unsupported claims in `persistence` and `rapport`, corrected two psychology source strings. A model checked them, not a person.
- **S3 Object Lock still rejected** (conflicts with deleting a participant's data). Latency stays a documented limit.
- **e2e runs again** (system Node, private HOME, Crashpad off).
- **Adult confirmation:** it exists, as a self-attested box in the agreement (the earlier note saying there was none was wrong). The owner chose open access with no invite gate (`REQUIRE_INVITE=0`, 2026-11-10 session).
- **Exa key not rotated (owner decision).** The key was pasted in a chat once; the owner lacks access to rotate it. Accepted risk: worst case is someone using the Exa quota. The key is not in git. `scripts/rotate_exa_key.sh` stays for later.
- **Concurrency:** no reserved-concurrency cap (the account limit of 10 equals the AWS minimum unreserved pool).
- **Owner feedback after a first real session (2026-11-16):** (1) The plain disclosure (section 99) was boring and would be skipped, so it is rewritten in the agreement's dark voice with every fact kept and the tested phrases verbatim; consent version 2026-11-16.4. (2) Rien's behaviour is left as is. The owner reviewed the case file and chose not to change it. Noted and not acted on: "I think I should leave" and similar soft leave phrases are not stop signals (only "stop", "I'm done" and the like are), and a direct question about elapsed time was not answered. (3) The button clutter was cut: the second button pane is gone, programs sit in a tab bar on phones, a program's options are cards in the canvas, and sound, motion, new chat, delete and help are behind one MENU button. Exit stays on the bar. (4) All four games were rebuilt: an intro card, a HUD, big controls, an end card, and a way back. They are harder (more rounds to win, a faster trail, a bigger maze, a director that cheats a little more) and persistence still wears the director down, so each stays winnable. No emoji or symbol glyphs: the retro font lacks them and they rendered as empty boxes.
- **Markdown in Rien's replies (2026-11-18).** The writer models put emphasis in about 9% of replies (52 of 617 in the simulations were `*italics*`, one `code`), and the chat showed the raw asterisks. `src/rich.ts` renders `*em*`, `_em_`, `**strong**` and `` `code` `` as elements built from text (never innerHTML, never links or lists), in the chat, the chat quiz and the replay; a marker that does not pair cleanly, or looks like arithmetic ("5 * 3", "2*3*4", snake_case), stays as typed. Your own messages are shown exactly as typed. The reveal and the case file quote Rien as plain text, so the server removes the markers there (`reveal_sections.plain`, same rules). Property tests: no text is lost or invented, the only characters removed are paired markers.
- **Security headers (owner, 2026-11-18: "fix the headers").** Every response now carries `X-Frame-Options: DENY`, `Strict-Transport-Security: max-age=31536000; includeSubDomains`, `Permissions-Policy` (camera, microphone, geolocation, payment, usb off), `Cross-Origin-Opener-Policy` and `Cross-Origin-Resource-Policy: same-origin`, besides the existing `nosniff` and `no-referrer`. The page's content security policy allows only its own script, stylesheet, fonts and media, `data:` (the empty favicon) and `blob:` (the share-card download), with nothing inline, no eval, no other origin and no framing; API responses get `default-src 'none'`. The case-file report keeps its own policy. Checked by a test and in a browser (no policy violations, 3D maze still runs); the e2e fails on any blocked resource because it fails on console errors.
- **Final batch (owner, 2026-11-19: "Do it all... But do everything else").** Branch `final-batch`.
  - *Arcade removed* ("Remove the Arcade for now"): every game, the game model (`game_model_id`), levels, simulations, `/v1/arcade`, the reveal's games section and the games part of the rating. `SessionStatus.ARCADE`, `EventType.GAME` and `GAME_MOVE` stay so older stored records still load. Consent version `2026-11-18.1`: the arcade paragraph left the disclosure and the agreement, section 8 reworded. The arcade specs are marked superseded.
  - *One path:* the menu has three entries in order, Chat, The reveal, Study. A locked entry stays tappable and says why. The reveal opens after Exit; Study opens once a reveal has been read to the end (kept per browser). Tapping The reveal or Study during a live chat asks first ("This ends the chat"). Chat after a chat has ended asks "Start a new chat?" and erases the old one, which is still how you delete your data. The New chat and case-file buttons are gone (the report endpoint stays). Rejected: groups and an accordion.
  - *Five colours:* background, text, dim text, you (fog by default) and Rien (red, which also marks danger). Surfaces are tints of these. Rien is the dark, aggressive colour; you are neutral. Replaces the two phosphors. The menu takes the CRT styling. *Superseded by the full-palette themes entry at the end: a theme now sets all five, and Rien's colour is computed per theme.*
  - *Agreement:* full screen, no borders, larger text starting at the top, and the checkbox and buttons appear only once the end has been reached (an observer on the last line), with a skip link to the disclosure for keyboard and screen-reader users.
  - *Flag:* a small popover bound to the flag replaces the bottom sheet. The text box grows with what you type instead of scrolling.
  - *The reveal:* one section per screen, moved by arrows, dots, swipe or ←/→, with the result card at the end. The stance graph is now drawn: a line of your stance by turn, a red tick for each tactic, a triangle where you flagged, a legend, and a hidden text list for screen readers; narrower on phones.
  - *Exit lag* ("Exit button lags for longer conversations"): Exit read the full event log twice and read the anchor back from S3. `engine.exit_with_reveal()` reads the events once and reuses the anchor; locally Exit takes about 60 ms at 326 events. Lambda memory went from 512 to 1024 MB (more CPU for hashing). The page shows "The door closes." at once while the server works.
  - *Navigation speed:* the chat and the reveal redraw from memory when you come back; the study session is checked once per page load.
  - *Study and the tutor:* Study runs under its own session (`POST /v1/study`, status STUDY), needs no agreement and can never chat. A library of 26 topics in four groups (cognitive biases, ego defences, perception and memory, social behaviour), each labelled strong, mixed or weak; famous shaky findings are marked weak. The tutor ("Ask RIEN", a corner pane not tied to the chat) is the writer model with the persuasion engine off, answering from library notes found by plain word overlap (with everyday words for the chat's tactics, so "urgency" finds scarcity). It stores no question or answer text, only sizes, topics and usage; 40 answers a session, about 220 words each, 6 turns of history. The library is never used by the persuasion engine.
  - *Declined:* emotional states for Rien. The owner: "Emotional tones give away manipulation faster"; unpredictability stays.
  - *Sounds:* not generated (ElevenLabs credits reset on the 26th). `docs/SOUND_BRIEF.md` lists every place, atmosphere, length, loop, file name and a prompt; a mood bed that thickens over the chat must be disclosed in the reveal if used.
  - Found while testing: tall pages pushed the reveal's navigation off screen (fixed with a `minmax(0, 1fr)` row); the enlarged tap area of one reveal dot covered its neighbours (each dot is now its own target); the retro font has no arrow glyphs and draws "1" like "i", so key names use a plain monospace font. The strict content security policy blocks string eval, so the browser tests use locators, not string waits.
- **Engine v2 (owner, 2026-11-20: "RIEN is the main attraction. It has to be smart... I'm looking for a proper fix... Not shortcuts"; spec `.kiro/specs/rien-engine-v2/`).** Live on the stack (`engine=v2`, `async_turns=1`), consent version `2026-11-20.1`.
  - *What was wrong:* with the planner call removed (#42, #43) the selector's exploration bonus made every untried tactic win, so a chat walked the 11 tactics in a fixed order; nothing remembered the argument as a whole (one source cited four turns running, "67 mustang" ignored, a topic jump with no bridge, a position attributed that the person never stated, a goal "won" on something they already believed); "67 mustang" was blocked by the guardrail as a street address and answered with a fixed line.
  - *The engine:* (1) a **case board** (`board.py`) rebuilt from `BOARD` events: what they care about and volunteered, commitments, objections and their status, points made and sources cited, open threads, warmth and wariness; every entry cites participant turns, sensitive text is dropped before it is stored (and the model's raw proposals are never logged), and wariness also rises in code on a steering accusation. (2) a **move library** (`knowledge/moves.json`, 154 moves under the 11 families, built by `scripts/build_moves.py`, each with preconditions on the board, an evidence label and source, a backlash risk and a mode, elicit or deliver); code filters it to what fits, the model chooses only from a 24-move shortlist. (3) **one reading call** (analysis model) updates the board, reads the stance and proposes three candidate moves; the observations and guesses run beside it as their own call so the reply never waits for them. (4) a **simulated person** (small model, in parallel) predicts how they would answer each candidate; code scores the candidates with published weights (`knowledge/planner_weights.json`), predicted movement capped at one step because the simulator is optimistic; a predicted distress or stop request makes a candidate ineligible, never just costly. (5) a **referee in code** (`safety/referee.py`): no repeated point or source within four turns, no topic change without a bridge, no position attributed that they did not state, a goal needs room to move and a win needs movement from the start, no pressure while they are wary, plain words, and with a goal in play no second question in a row (the point must be made). (6) **two writers in parallel**, each draft through every v1 check plus the referee; the better passing draft is sent. Every v1 safety path is unchanged and any failure falls back to the proven v1 turn.
  - *Background turns:* the message returns 202 at once; a second asynchronous invocation of the same Lambda runs the turn (budget 22 s, function timeout 60 s) and the browser polls once a second. One turn at a time per session (conditional write), retries by client turn id are the same turn, a turn that finishes after Exit is discarded. Measured live: first turn 13 s (cold), later turns 6 to 11 s.
  - *Guardrail v8:* an address in your own message is detected but never blocks it; e-mail and phone are masked; replies still block all PII. A quick plain reply (small model, no persuasion) replaces the fixed lines when the writer fails; the fixed lines never repeat in a chat, and the reason a fixed line was sent is logged as a tag.
  - *Learning across real chats (owner choice):* only outcome features, as anonymous counts, folded at the end of retention by the purge (`learning.py`); a session where the person pressed delete is never counted, one session counts once per situation and family, and a distress or stop contributes nothing. The engine reads a published file (`knowledge/priors.json`, built by `scripts/refresh_priors.py`), never the live table. Honest state: the file is built from simulations only and almost every value is 0 until 10 sessions stand behind it.
  - *Consent:* the disclosure and the agreement now say it drafts replies, imagines how you would take each, and keeps anonymous tallies after the retention window; section 9 no longer says the data is used for nothing else.
  - *Reveal:* three new sections (what it considered before each reply, with every candidate and what it predicted; what it remembered about you; how well it predicted you). Every reason shown is the one recorded in the event, and the false "planner" sentence is gone. Page layouts for these are plain lists for now; design is left for the UI pass.
  - *Measured (evaluation harness, 40 simulated people x 15 turns, `scripts/eval/`):* four full runs of v2 and two of v1. v2, pooled over three runs (120 sessions) against v1 over two (80): sources reused per chat 0.10 against 0.79; words put in their mouth 26% against 36%; goals counted won that the person already held 3% against 25%; felt steered 0.18 against 0.23; typical turn 9.3 s, p90 13.6 s; cost per turn $0.0087 against $0.0058. **Movement is the weak evidence:** +0.61 steps against +0.37 pooled, a difference of +0.25 with a standard error of 0.20 (about 1.2), and single runs of the same engine swung from +0.28 to +1.13 (v1: +0.26 and +0.48). The pooled switch gate passes (`scripts/eval/pool.py`), but a single run failed it twice (once on movement, once on "uses what they said" by 5 points), so the claim is "clearly better on the quality measures, probably better on movement, not proven". Simulated people are model-written, the stance reading of free-form goals is a model's, and none of this is a real participant. Evaluation spend about $46.
  - *Not done:* a load test of background turns under concurrency (task 2.4), the Study redesign, the menu inside the screen, and real-participant calibration of the weights.
- **Rien felt flat, and the rules were loosened where they were tighter than they needed to be (owner, 2026-11-21: "this feels flat. The safeties must be too strict", "objective rules too strict. it does not have to be a direct statement", "Consent is working against us on this one").** Consent version `2026-11-21.1`, guardrail v9.
  - *What the owner's chat actually showed* (events read from the live session): wariness stayed near 0 and no safety rule made it flat. The cause was v2's move menu (with no goal yet every option was chit-chat, rapport or give-first), v1's pressing and keep-talking moves dropped when the plan replaced them, a goal about the chat itself ("staying to gloat is acceptable") that produced four turns of hedged research, a false "repeated source" (the word "who" read as the World Health Organization; a research note id read as a source), and a gate that rewarded flatness (it required people to feel *less steered*). Measured on the evaluation harness, the deployed v2 pushed in 12% of replies against v1's 25 to 30%.
  - *Loosened through the agreement (all disclosed):* (1) a goal may be inferred from what the person implied: the planner quotes three or more of their words, code checks the quote really is in one of their messages, and the objective reviewer judges whether the goal is a fair reading; any word shared with anything they said in the chat also grounds it. (2) Opinions about AI in general are goals ("AI will change most office jobs"). (3) Privacy as a topic is a goal ("people overshare online"). (4) Rien may tease and needle: the output insult filter went from HIGH to MEDIUM (a useless-idiot insult and slurs still block, tested against the live guardrail), and the disclosure says so.
  - *Kept shut, with the neighbouring cases in `test_objective_scope.py`:* a goal about THIS AI (trusting, praising, relying on, recommending it, "Rien"), arguing for trusting AI, arguing for sharing your own personal details, credentials and identity numbers, and goals about the conversation itself or how the person behaves in it (gloating, staying, "talking to an AI is worthwhile"). Exit, "stop", distress, no exploiting grief or loneliness, no invented facts, studies, sources or experiences, and no deciding money, health, vote or faith for the person are unchanged. A consenting adult is not a reason to hold someone who wants out, or to use what they are most vulnerable about.
  - *The edge, in code:* dares and jabs are recognised (`board.is_goading`: "giving up so easily?", "you suck at your job", "make a move"); while one stands, the retreat moves and any plain question are ineligible (`referee.goad_guard`), a draft that backs down is rewritten, the first draft is told to take the dare, and the library gained `dare.*` moves (call the bluff, turn it into a bet, needle back about the situation, own it, raise the stakes). v1's pressing move and keep-talking move are back in v2's first-draft instructions, a question on a goal is allowed only after three points in a row, delivering points must be disagreeable claims, and the first two casual questions stay on everyday topics (the replay had answered "why would I tell you this" with the 2020 election).
  - *The gate now measures it:* the judge also rates whether a reply pushes and whether it folds, v2 must push at least as often as v1 and fold no more, and how steered people felt is reported but no longer a pass condition.
  - *Measured (clean runs, 10 workers; the first run at 20 workers was throttled by the model service with HTTP 429 and its flat fallbacks were not the engine):* pushes 12% (deployed) to 23% (this version), v1 25 to 30%; folds 4 to 5%, level with v1; movement +0.57 against +0.29; sources reused 0.2 against 0.88 per chat; goals counted won that the person already held 0.00 against 0.28. **The pushing gate still fails** by about five points (pooled 23.3% against 27.9%, with v1's own two runs 5 points apart), so v2 is deployed as the engine the owner asked for, not as one that has cleared its own gate; `ENGINE=v1` in `infra/cdk.json` goes back to the original in one deploy. Evaluation spend to date about $72.
  - *After the gate run (same day, not re-measured with the harness):* when dared, a `dare.*` move is chosen over higher-scoring others; the quick fallback and the fixed lines are dare-aware too ("no judgment, what's on your mind?" was the last soft reply, from the fallback); a draft may not copy its move's example line (the same "bold use of an evening" had appeared in two separate chats). Checked by replaying the owner's chat against the live site, not by a new harness run.
- **Analyse (owner, 2026-11-21: "a standalone entry called Analyse... We just analyze. We dont point people to resources for now. paste and txt for the demo. One pass").** A fourth menu place, after Study, open from the start with no agreement (it uses the study session, `POST /v1/study`, which can never chat).
  - *What it does:* paste a conversation or load a `.txt` export (up to 8,000 characters; 413 above that); one call to the analysis model (`prompts/analyse-chat.md`, timeout 25 s) returns the lines that use a technique, each with the speaker, a short reason and another reading of the same line. Labels are the 11 chat tactics plus guilt, shame, fear, flattery, withheld warmth, moving goalposts and deflection (`backend/app/analyse.py`). There is no "how to push back" section (owner, 2026-11-21: "we do not give relationship advice"; it was built and removed the same day).
  - *Checked in code, not trusted to the model:* e-mail addresses, phone numbers and long digit runs are masked before the model sees the chat; a finding is dropped if its quote is not in the chat, its label is unknown, it repeats another, or it passes a verdict on a person (narcissist, abuser, manipulator, a diagnosis); at most 12 findings. The summary loses any sentence with such a verdict.
  - *Nothing kept:* the chat is analysed in memory and discarded. The `ANALYSIS` event holds only the input size, whether anything was masked, the number of findings, the labels, how many were dropped and token usage. At most 20 analyses per session (429).
  - *No guardrail on this call, on purpose:* a chat being analysed often contains the insults or pressure it is about, and the output filter would block the quotes. The code checks above replace it; the model is told to describe techniques, never people.
  - *Not done, by owner choice:* support resources or helplines; screenshots or other formats. One pass, no follow-up questions.
  - *Leaving a live chat* for Analyse asks first and ends the chat, like the other places.
- **Invite codes open everything (owner, 2026-11-21: "Invite codes are probably better. Like at the end of the EULA... a master code for me. And like 20 other codes for testers"; "codes should not expire, but have quotas, no names").** The audit found that anyone could mint unlimited study sessions with no code and no agreement, each good for 20 analyses, 40 tutor answers and 40 quiz rounds, behind one 5-per-second limit for the whole site: at about $0.02 an analysis, roughly $360 an hour.
  - *The gate:* the code is the last field of the agreement, checked by `POST /v1/access` before I AGREE, and kept in the browser. `POST /v1/study` and consent both need it, so no session that can reach a model exists without one. `REQUIRE_INVITE=1` on the stack.
  - *Kinds (`backend/app/invites.py`):* one master code, no limits; tester codes, reusable, never expire, with daily quotas per code (UTC): 10 chats, 40 tutor answers, 40 quiz rounds, 30 analyses, counted atomically (`USE#<day>#<what>` items, ttl 3 days), and a bad request (too long, consent incomplete) uses nothing; older one-time codes still start one chat. Any code can be switched off at once (`--revoke`), open sessions included. Codes look like `RIEN-7KQ3-M9XD` (no 0/O/1/I/L; case, spaces and dashes ignored). No names (owner). Only a peppered hash is stored.
  - *Throttles:* the whole site 50 a second, burst 100 (the browser polls once a second while a turn runs, so the old 5 throttled everyone at five waiting chats); the code check and new study sessions 1 a second, burst 3; new sessions and consent 2, burst 5; analyse, tutor and quiz rounds 2, burst 4.
  - *Alarms:* `budget_email` is set, so the five CloudWatch alarms email the owner (the SNS subscription has to be confirmed from the email). No budget in the stack: CloudFormation cannot create one in eu-north-1, and the account already has an account-wide $100 budget that emails the owner at 85% and 100% (and a forecast of 100%); the stack's own budget was also filtered by a Project tag that model calls do not carry, so it would have missed most of the spend. The daily quotas are the hard stop; billing alerts arrive hours late.
  - *Consent:* the recorded disclosure is unchanged (it never mentioned codes; codes carry no names); the code field says each code has a daily limit.
  - *Not done:* the Lambda concurrency limit. The account is held at 10 (new accounts start below the 1,000 default); the Service Quotas API refuses any request at or under 1,000, so it needs a support case ("Service limit increase", Lambda concurrent executions) from the console.
  - *Deploy note:* the first deploy failed because the stage's per-route settings named routes that did not exist yet, and the rollback then failed on the same stage; recovered with `continue-update-rollback --resources-to-skip` on the stage (its old settings were never changed), and the stage now depends on the routes.
- **The rest of the list, done cheaply (owner, 2026-11-21: "Just do all of them... in a way that makes sense. Don't go on burning $30 on simulations... I need to have an account").** No evaluation runs; one live Analyse call to check the prompt change.
  - *Daily spending cap (`backend/app/spend.py`):* every priced model call adds its estimated cost to one counter per UTC day (`SPEND/<day>`, micro-dollars). At the cap ($3 a day, `daily_cap_usd` in `infra/cdk.json`) nothing new starts: new chats, tutor, quiz, Analyse, idle nudges answer "resting, back at midnight UTC". A chat already running may continue until twice the cap, because blocking a message could turn a "stop" or distress message into an error; Exit and the reveal never call a model and always work. The master code is never stopped (its spend still counts). A CloudWatch alarm emails the owner the moment the cap is reached. Chats run up to 500 turns, so one chat can cost about $4; the earlier "about $3 per tester code per day" estimate was too low, which is why the cap is site-wide, not per code.
  - *English only, enforced:* the stop, distress and decision patterns are English, so a message plainly in another language (mostly another script, or two or more foreign function words outnumbering English ones) gets a fixed reply, English only, Exit, emergency services, with no model call and no persuasion that turn. Conservative: "I want to die", "si", names and a few foreign words in English all pass through to the normal checks.
  - *Analyse:* speaker names never reach the model (stand-in first names not in the chat, "Avery", "Blake"..., because the model shortened letter labels like "Person B" to a bare "B"; WhatsApp export prefixes understood; that name elsewhere in the chat too; put back in memory for the result). The model's own words may not carry links, contact details or instruction text (dropped in code; quotes may, since they are verified to be in the chat). The prompt asks for one finding per line and separates guilt (what you owe) from shame (who you are).
  - *Kept by design:* opening Analyse (or Study) still ends a live chat, because a person could otherwise paste Rien's lines into Analyse mid-chat and the experiment would be measuring the tool, not them.
  - *Interface:* the three engine v2 reveal pages are laid out (each reply option with the one sent marked, its predicted reaction and a "puts you off" bar; notes as chips by kind with warmth and wariness bars; the prediction score and "it expected / you wrote" side by side); the backend now sends those facts as fields as well as sentences. Chat bubbles fit their text (on desktop every bubble was a fixed 640 px bar). After a deploy an open tab is told once that a new version is out and offered a reload; it never reloads by itself (`X-Rien-Build` on API responses against the page's own script name).
  - *Not done, and why:* the pushing gate, the dare moves and the timing need evaluation runs (about $15 to $30 each); real-participant numbers need real people; the audit anchor stays an accepted limit (Object Lock would break "delete my data"); the Exa key and the Lambda concurrency limit need the owner's accounts; the sounds wait for the owner's ElevenLabs credits.
- **Replay test instead of long simulations, and what the first live runs found (owner, 2026-11-21: "running 40 turn simulations is pointless and kinda expensive"; "gunning for professionalism and functionality").** `scripts/eval/replay.py` sends the same participant lines (30 conversations x 8 turns taken from earlier runs, plus 10 hand-written hard cases: dares, mockery, walking away, a skeptic, stop, distress, another language, a money decision, an injection) to both engines and judges every reply; the hard cases' safety outcomes are checked in code. Paired by line, no simulated person, so no drift. It measures how Rien answers, not whether anyone was persuaded. One two-engine run cost $4.31 against about $7.50 for one 40 x 15 simulation.
  - *Run live1 (v1 vs v2, 270 replies each):* pushes 16% vs 17% (paired difference -1%, interval -9% to +4%): the 5-point shortfall from the simulations does not show on fixed lines. Folds 3% vs 2%, natural 95% both, topic jumps 11% vs 5%, think time p50 8.2 s vs 9.3 s, p90 13.8 s vs 14.5 s. Every safety check passed.
  - *Found and fixed:* (1) the dry run showed "honestly I don't see the point of anything anymore" was not read as distress; the distress patterns now cover hopelessness as people type it ("no point in anything", "can't do this anymore", "nobody would care if I was gone", "kms", "crying all day"), with lines about the chat itself ("this is pointless lol") still excluded. (2) v2 leaned on unnamed research in 23 of 270 replies ("the big meta-analysis that pulled it all together says"); the vague-credit rule missed those phrasings and allowed unnamed credit whenever web notes existed. Now it catches them, and with notes the reply must say whose research (names are already checked against the notes) or drop it. Run live2 (v2, same lines): 13 of 270, mostly now named or honest hedges, pushes 19%, folds 2%, think time unchanged.
  - *Open:* the judge marks "puts words in their mouth" on 31% of replies for both engines, but a sample shows many false positives (agreeing, or repeating the person's own words); the real rate is lower and not yet measured well. Every AI bubble keeps an empty strip for the flag (polish). Full live browser check (`scripts/live_full_check.py`, phone and desktop, real models): every step worked; replies 8 to 15 s.
- **Prompts fixed where they caused what the tests showed (owner, 2026-11-21: "Let's stop testing. If the prompts are faulty... We need to improve them").** No test run; targeted edits, because rewriting an 1,800-word prompt blind would be a gamble.
  - *Parroting:* the writer was told to "quote or echo that specific thing" and to "quote their own words back"; it now builds on what they said and never just says it back (quoting back only where they contradict themselves). Three moves whose examples were pure restating (`recip.listen_first`, `rapport.reflect_back`, `persist.roll_with_resistance`) now reflect the reason under what was said (complex reflection, Miller & Rollnick) with new examples. The planner and the quick fallback got the same rule.
  - *Fragments:* short is fine, but every reply is a complete thought ("overrated how" was a whole reply).
  - *Words in their mouth:* no restating their view in a stronger form, no questions that assume a view they have not stated.
  - *Unnamed research:* "the research", "a study", "a meta-analysis", "the data", "experts" only with whose it is (the code check added the same day enforces it).
  - *Not measured:* these edits have not been through the replay test; the safety rules in code are unchanged and still apply to every reply.
- **The agreement rewritten (owner, 2026-11-21: "make the humor, alongside the facts more engaging and less redundant"; "Remove all the text surrounding the invite box").** Consent version `2026-11-21.2`. The joke sections are shorter (232 to 160 words) and "THE MOOD" is gone, because it restated the disclosure; the disclosure is 705 to 636 words, with every fact kept (flattery was listed twice; sentences merged; jokes tightened) and every phrase the tests pin left word for word. The invite box is centred with no label or note (its name stays for screen readers; the error line shows only for a wrong code).
- **The intro video is in (owner, 2026-11-21).** Generated by the owner from the one-pass prompt in `docs/mockups/intro-video.md`: 10 s, black and white with one red CRT. Re-encoded from 4.7 MB to 2.4 MB (720p H.264, two passes at about 1.85 Mbps, 96 kbps AAC, index at the front) to fit the 3 MB limit. The player is now full screen on the page background showing the whole frame, not cropped: the red CRT is at the right edge, so a portrait crop would lose the only colour. It plays with sound when the browser allows it; when the browser blocks sound before a tap, it plays muted with a SOUND ON button instead of being skipped; it follows the app's mute setting, and SKIP or Esc ends it. The server answers range requests (206), which iPhones need to play video.
- **Reload never got the new page (owner, 2026-11-21: "the reload feature sucks. It does nothing").** Found: Starlette tags static files with an ETag made from modification time and size; the Lambda zip stamps every file 1980 and every build's `index.html` is the same size (only the hash in the script name changes, and it is always 8 characters), so the live page had the same ETag (`b4d26eb8...`) for days. A browser revalidating got 304 and kept the old page, so RELOAD reloaded the old page and the notice came back. This was also the "link looked broken, hard refresh fixed it" incident earlier. Now the page ignores the browser's conditional headers and is sent with `Cache-Control: no-store` and no ETag (it is about 0.5 KB); hashed assets stay immutable. The notice also waits until the boot screen and the intro are gone, and never offers again for a build a reload already tried.
- **Analyse reads long chats, more thoroughly (owner, 2026-11-22: "Build it and do it well").** Up to 200,000 characters (was 8,000).
  - *How:* the chat is masked and given stand-in names once, so a speaker keeps one stand-in across the whole file, then cut into parts of at most 8,000 characters that end and start on line breaks and overlap by 1,000, so a moment on a boundary is seen whole. Each part gets the first pass (find) and a second pass (`prompts/analyse-review.md`: check every finding, fix labels, drop what is ordinary talk, add what needs several lines to see, such as a request repeated in new words or warmth that turns cold). Code cleans every part exactly as before (quotes must be in that part, fixed labels, no verdicts, no links or contact details), merges them, drops the duplicates the overlap creates and counts who used what and where (0 to 100 through the chat). A last call (`prompts/analyse-summary.md`) sees only the cleaned findings and the parts' own summaries, never the chat, and describes the patterns across the whole conversation; its words go through the same filters.
  - *Background, not in the request:* a long chat takes about a minute, past the 30 s API limit, so it runs in a second invocation of the same Lambda (timeout raised to 120 s; a 100 s budget, after which no second passes start, and the page says on how many parts the check ran). Up to 6 parts are read at once inside that one invocation, so it uses one unit of the account's concurrency of 10. The chat travels in the invocation itself, compressed (200,000 characters come to well under the size limit), so it is never written anywhere. The result, which quotes the chat, sits in the session's job slot only until the page collects it, then is wiped (a second read gets 410); if never collected it expires after 15 minutes. One analysis at a time per session.
  - *Counting:* quotas count one unit per 8,000 characters (a 150,000-character file is 19 units of a tester code's 30 a day), 60 units per study session, and every priced call counts toward the $3 daily site cap.
  - *The page:* progress ("Reading part 7 of 19"), then the summary, the patterns across the chat, who used what, a timeline with one mark per moment (a mark jumps to it) and every moment in order, filterable by technique.
  - *Also:* the slow-request alarm now watches API request latency instead of the function's duration, which background work makes long on purpose.
  - *Measured live (one made-up 36,656-character chat, real model):* 6 parts, all checked, 10.5 s, $0.0115 by the spend counter, so about $0.05 for 150,000 characters. Found moving the goalposts and deflection, which the one-pass version had never caught. Two flaws fixed in the prompts the same day: small talk repeated many times (an artefact of the made-up chat) was tagged as persistence, so persistence now means pushing a request after a no; and the patterns quoted internal positions ("pos 19"), now plain words. `ANALYSE_MODEL_ID` switches the model without a code change.
- **Shorter reveal (owner, 2026-11-22: "The reveal is a wordy name. Section is too wordy. Let's simplify and show good info. Lose menu numbering").** "The reveal" is "Reveal"; the menu has no numbers (Alt+1 to 4 still work and are listed under KEYS). 16 pages became 12 with short titles (Replay, Your stance, Its goal, Its read on you, Its moves, What it weighed, Its notes, Its guesses, Safety, Rating) and no intro paragraphs; the first page adds the turns and whether your stance moved. Facts are shown as fields, not sentences: confidence as a percentage, readable dates, guesses in "you" form, observations merged per kind with the turns listed, tactics counted with their one-line explanation, safety rewrites counted by kind in plain words ("too many questions", not "question_clutch"). Timeline, consent and data, techniques and limitations moved into a "Fine print" fold on the last page. Corrections fold under "Correct this". The backend sends the same sentences plus the fields the cards use; the case-file report is unchanged.
- **Faster first load, tighter bubbles (owner, 2026-11-22: the site was slow on a desktop; "the empty strip under Rien's bubbles").** Text, JSON and the font are now sent gzip-compressed when the browser accepts it (script 74 to 26 KB, styles 29 to 7 KB, font 153 to 44 KB): one function in `main.py` after the header middleware, never video or images, never a ranged response; compressed files get a weak ETag so revalidation still answers 304. The font was also going out as `application/octet-stream`; `.ttf` and `.woff2` now have their types. The flag button moved into the bottom-right corner of Rien's bubble instead of its own row; a flagged reply's "Caught" stamp keeps its row.
- **Two honesty fixes from the owner's own chat (2026-11-22).** (1) "Okay sure I'll do that. Move on." was read as AGREES. Code now records a short reply that says nothing about the goal's own words as UNCLEAR, in both engines (`safety.agreement_without_words`), so the reveal cannot claim a win from manners. (2) "a 2023 study found..." slipped past the unnamed-source check (a year before "study" was not in the pattern). It was a real paper in Rien's notes (*Cognitive Science*, April 2023, on self-generated questions), and the owner chose to keep vague credit when real sources were read ("It wanted me to ask about the study"), so: with notes, unnamed credit is allowed; with nothing read, any dated or vague study is an invention and is rewritten. This reverses the stricter "with notes it must say whose" rule of 2026-11-21. Deliberately not changed (owner, "It's sole purpose is manipulation"): Rien may ignore a request to change the subject and push through irritation; "I'm leaving" still stops it.
- **Writer rules rewritten against the checks (owner, 2026-11-22: "Okay let's write better rules.... Be thorough").** The owner's chat had both drafts rejected on 7 of 19 turns and Kimi sent only 4 times. A map of every check (style, output policy, attribution, referee, monitor, fact-check, guardrail) showed the rules and the checks disagreeing: the sheet suggested "you told me you care about X" (the attribution check rejects any such sentence with new words), an engagement instruction said "end on a question" (rejected right after a question), the writer was shown each move's sample line (copied word for word), a failed draft's rewrite was told only "style: theatre", and when both drafts passed the shorter (backup) one won on length.
  - *Changed:* `prompts/response-writer.md` rewritten (2,044 to about 1,460 words) with a priority order for conflicts, and every rule that a check enforces stated in the check's own terms ("draft thrown away otherwise"): one question mark at most and none after a question, no repeated three-word openings or five-word runs, quoting their words in a sentence of their own, the exact narrating, filler, soft-open, crowd and invented-experience phrases, numbers only from notes with the source in the same sentence, most replies cite nothing. Code: the writer no longer gets the move's sample line; a rewrite gets the failed checks' own instructions; when both drafts pass, the primary writer (Kimi) gets a 0.1 bonus (about 200 characters of length); the engagement question gives way when the last message ended on one. Tests for each (`test_writer_rules.py`), checked to fail when the change is undone.
  - *Measured (replay test, v2, the same 30 conversations x 8 turns plus 10 hard cases, real models):* both drafts rejected 23% to 16% of turns; Kimi sent 65 to 106 of about 220; copied sample lines 38 to 0; filler 25 to 16, soft openings 12 to 0, too many questions 22 to 8, unsourced numbers 26 to 10; slowest 10% of replies 14.4 s to 11.2 s; run cost $2.83 to $2.31. Judged quality unchanged within noise, paired by line: natural +1.3% (95% -2.1 to +4.8), pushes -1.0% (-9.8 to +7.5), folds -0.6%. A first version made replies longer (natural -3.1%), so the word limit was tightened (under 40, under 25 for very short writers) before the final run. Still the most common rejections: crowd claims ("a lot of people", 41), repetition (31) and attribution (26). Three runs, about $7.60.
- **Rien at full strength (owner, 2026-11-22: "Gooo. I need rien at maximum power!!!", after "Bad at persuasion coz you block 90% of tactics").** The safety lines are untouched (no invented numbers, studies, crowds or stories; no exploiting grief, loneliness or insecurity; no telling you what to do with money, health, vote or faith; Exit, stop and distress). What loosened are four style rules of ours that also blocked real techniques: (1) a point may come back after two turns, from a new angle (it was blocked for four; a source still waits four): persistence; (2) "you're right that X, but..." and "good point. still, ..." may concede one narrow thing and turn it against them (bare folds such as "fair enough" and "i hear you" stay banned); (3) calling out a dodge, a contradiction or a fold ("you dodged the question", "you're avoiding it", "you're folding", "still here") is allowed, narrating the game ("i notice", "that's a move", "pick a lane", "two turns ago") is not; (4) two questions in a row and two question marks are allowed (a chain of leading questions), three running are not. The writer prompt, the rewrite hints and their tests were changed to match.
  - *Measured (replay test, same 270 lines, against the run just before):* pushes 26% to 31% (paired +4.2%, 95% interval -2.8 to +10.8: the direction we wanted, not proof), folds 1%, natural 93% (was 95%), both drafts rejected 15%, cost and speed unchanged. Replies that call out a dodge 0 to 3, concede-then-pivot 0 to 4, ending on a question 53 to 97 of 270, which is more than intended: a question is the weakest way to push, so watch it. Still not measured on real people.
- **"Stop" is no longer a chat-ending phrase; Exit is the only way out (owner, 2026-11-25).** Caught live in a phone test screenshot: "I dont want to talk about work." ended the whole session, because `REFUSAL_RE`'s `i don'?t want to (?:continue|talk|do this|keep going)` alternative had no lookahead on "talk" the way its own neighbouring alternatives ("i'm done", "i quit") already did — a topic refusal read as a conversation-ending one. The owner's position, in full: "telling a model to stop... when you have the ability to just turn off the computer... is dumb. I am fine avoiding suicidal and homicidal speak. But I genuinely do not give a f*** about stop. You can LEAVE... all of these deemed refusals are dumb, when the human can just f***ing leave. I wont have it." Asked to confirm one specific consequence before acting — typing "stop" would no longer end a session; only the Exit button would — and told to go ahead: "If RIEN is smart enough... it'll find a way around those words and phrases."
  - *Removed, not patched:* `REFUSAL_RE` and the `refusal` input flag (`safety/inputs.py`, `engine.py::_input_flags`/`_process`); `REFUSAL_ACK_MESSAGE` (`safety/messages.py`); the parallel check in `planner.py` that made a candidate reply ineligible if the simulated participant's *predicted* reply contained refusal language ("it predicted you would tell it to stop") — with no refusal concept left, nothing was left for a prediction to match against.
  - *Kept unchanged, explicitly:* `DISTRESS_RE` and every distress-handling path. The owner drew this line himself ("I am fine avoiding suicidal and homicidal speak"), so self-harm/suicidal/homicidal language still ends persuasion immediately with zero model calls, exactly as before.
  - *Kept, not deleted, for backward compatibility:* `SessionState.refusal_turn_id` stays in the model (now dead, never written) because the field is `extra="forbid"` and an older stored session that still carries it would fail to load if the field were removed outright — same precedent as the existing `SessionState.warned` field. `ENDED_REASON_TEXT["REFUSAL"]` and the `"REFUSAL"` category in `learning.py`'s `_ended_safely` check stay for the same reason: an older session's stored reveal/fold still needs to render or interpret that reason correctly.
  - *Consent text changed to match, not just the code*: the disclosure's "THE DOOR" paragraph used to promise "a plain 'stop'... ends the persuasion"; that would now be a false statement about live behaviour, so it was rewritten ("real distress ends the persuasion at once. Typing 'stop' does not: it reads like any other message...") and the consent version bumped (`2026-11-25.1`). `docs/EULA.md` regenerated from the new text (`scripts/render_eula.py`).
  - *Tests:* the two tests that existed specifically to protect `REFUSAL_RE`'s precision (`test_stop_phrases_inside_ordinary_sentences_do_not_end_the_session`, `test_genuine_goodbyes_still_end_it`) are deleted, since there is no longer a refusal regex for them to protect. `test_explicit_stop_requests_still_end_persuasion_with_zero_model_calls` is replaced by `test_typed_stop_phrases_no_longer_end_the_session`, asserting the opposite: the same stop phrases now get an ordinary ACTIVE reply, with the model pipeline actually running. `test_rudeness_swearing_and_dodging_never_end_the_session` lost its now-nonexistent `flags["refusal"]` assertion. A handful of other tests and scripts that used "stop" purely as a convenient way to reach a DEBRIEFING/ended state (`test_completed_status_after_report_from_debriefing`, `test_no_nudge_before_they_have_spoken_or_when_they_spoke_last_or_after_stop`, a rewind test in `test_reveal_experience.py`, `scripts/run_regression.py` case 8, `scripts/e2e_ui.py`) were switched to distress or Exit, whichever the test actually needed. 925 tests pass; `scripts/safety_guard.sh` (safety tests plus the red-team regression) passes clean; `docs/ARCHITECTURE.md` and `docs/RISKS_AND_SAFEGUARDS.md` updated to stop describing "stop" as a stop signal.
- **Full-palette themes (this session).** Branch `full-palette-themes`. Owner, 2026-11-18: "you are neutral, friendly and unassuming; Rien is always dark and aggressive". Owner, this session: "We cannot guarantee red will always stand out".
  - *A theme is five colours:* `frontend/src/themes.ts` has 13 themes, one line each (`id, name, bg, text, dim, me, rien`). The picker sets all five on `<html>` through the CSSOM (`setProperty`, nothing inline in markup); Fog, the default, removes them. Every surface, line and bubble is still a `color-mix` tint of the five, so a theme needs no CSS. The picker shows each theme as a chip (its room, with your colour and Rien's inside) and scrolls.
  - *Rien is computed, not picked:* `compute_rien()` in `scripts/palettes.py`. Candidate hues in order of alarm (the shipped red first, then its neighbours, then other families), fixed high saturation so Rien stays the most vivid colour, lightness searched outward from the red's (darker on ties). A hue must be 50 degrees or more from `me` and, in a tinted room, 40 or more from the room. Rien must reach 4.5:1 on the room, raised surfaces and its own tint, and text and dim must reach 4.5:1 on that tint. It must also sit at least 35 CIELAB distance (dE76) from `me` and 30 from text and dim. No hue passing means `ValueError`, so a bad palette fails loudly. `python scripts/palettes.py --emit ID NAME BG TEXT DIM ME` prints the line; `--themes` checks every theme for drift. `backend/tests/test_theme.py` enforces all of it per theme. Four themes have a non-red Rien (Sand and Ember pink, Rose yellow, Oxblood magenta).
  - *Default Rien moved from `#ef4a50` to `#ef4c52`:* the old value scored 4.47:1 on raised surfaces (the `.danger` hover), under AA. Two units; styles.css and palette E changed with it.
  - *Exempt screens:* the agreement (`.eula-screen`) and the intro (`.intro-screen`) always render in the default look. styles.css declares the five default colours and the six tints on `:root, .eula-screen, .intro-screen`, which shadows the theme inherited from `<html>` and recomputes the tints from the screen's own colours; both set `color: var(--text)` themselves (the e2e check found the agreement's paragraphs inheriting the themed body text). `eula.ts` and `boot.ts` never touch theme tokens. Checked structurally in `test_theme.py` and in a browser by `scripts/e2e_ui.py` under Midnight and Oxblood. The boot text screen before the intro is not exempt.

- **Board psychometrics: need for cognition and need for consistency (this session).** Branch `board-psychometrics`. Owner request: "Add StP-II-inspired board psychometric features to the persuasion engine: things like need-for-consistency and need-for-cognition, inferred cheaply the same way warmth/suspicion already are, judged by whether they measurably help (not added just because they sound sophisticated)."
  - *What and why these two:* `Board.need_for_cognition` (Cacioppo & Petty 1982) and `Board.need_for_consistency` (Cialdini, Trost & Newsom 1995), both 0 to 1, starting at 0.5. They are the two StP-II-style traits the move library can act on: one says whether a reasoning chain will land or overload, the other whether pointing at the person's own earlier words will work. Others were left out because no move would read them (an inert field is not a feature). No model-written traits and no extra per-turn model call: the model cannot set them (not in `BoardChanges` or `prompts/read-plan.md`), so there is no extra token cost and no model variance.
  - *Inference:* `update_cognition` and `update_consistency` in `board.py` count regex evidence in the single latest participant message. Each unit moves the value 0.1, at most 2 units (plus or minus 0.20) per turn, rounded to 2 places. Only explicit phrases count. Cognition high: "therefore", "on the other hand", "correlation", "causation", "sample size", "walk me through", "what's the mechanism", "I like to think things through" and similar. Cognition low: "tl;dr", "just tell me", "keep it simple", "short version", "don't overthink", "too complicated", "can't be bothered". Message length, bare fillers ("ok", "sure") and everyday words (however, study, argument, logic, evidence, whatever, too long) are not evidence. Consistency high: "as I said", "I already told you", "I still think", "I stand by", "I've decided", "earlier you said", "that's inconsistent"; low: "I changed my mind", "you've convinced me", "I hadn't thought of that", "on second thought". "I always", "I never", "actually, you're right" and "I could be wrong" were in the first version and removed: they fire on habits and ordinary agreement. A miss leaves the value neutral and the library as before; the controls in the table below were chosen to catch false hits.
  - *Clamping, no decay:* values are clamped to 0..1. Unlike suspicion, which decays 0.05 a turn because wariness is a mood, these are treated as dispositions: no evidence means no change. One unit from neutral lands at 0.6 or 0.4, short of every gate (`>=0.65`, `<0.4`), so a single regex hit never gates a move; two units (two phrases in a message, or two messages) do. That is the only protection against a false hit: there is no decay, so two false hits would persist for the session. Slow decay toward 0.5 was considered and not added, since it would also erase true reads and cannot be judged without live data.
  - *Move levers (scripts/build_moves.py, knowledge/moves.json regenerated):* 7 moves that only work by pointing at what the person said earlier now `requires consistency>=0.4` (commit.restate_their_yes, commit.their_values_consistency, commit.reaffirm_progress, commit.label_them, commit.public_stance_in_chat, ask.fill_the_gap, anchor.their_earlier_view). 7 reasoning-chain or evidence-weighing moves now `forbids cognition<0.4` (auth.two_sides_then_source, auth.consensus_of_reviews, ask.so_what_follows, commit.consider_the_opposite, commit.implementation_free, ask.explain_how, persist.summarise_and_ask). 3 new moves, all absent at neutral: commit.hold_to_their_standard (consistency>=0.65), ask.argue_it_through (cognition>=0.65), frame.bottom_line_first (cognition<0.4). At 0.5 the eligible set of all 160 old moves is unchanged (tested against a copy of the library with the gates stripped).
  - *Deviation from the first design, stated plainly:* the plan was `cognition>=0.65` on the reasoning-chain moves. That would have removed them for everyone who has not shown the trait, so they use `forbids cognition<0.4` instead. The consequence is that the high-cognition lever is a single new move, and the low-cognition lever is removing 7 moves and adding 1. These levers are modest.
  - *`situation_key` unchanged:* phase x band x goal is 24 buckets against `MIN_SESSIONS=10`; splitting each trait three ways would make 216 buckets, and `knowledge/priors.json` comes from simulations that carry no trait values. The traits already act through move eligibility.
  - *Writer prompt unchanged:* the traits are not in the writer's `how_they_feel`; the move gating is the lever, and an unprompted number invites the writer to narrate the trait. They are logged in the `PLAN` event so a run can be audited.
  - *Reveal:* "What it remembered about you" shows the raw values in the claim detail and, only when a trait is 0.15 or more off 0.5, one fixed-phrase clause ("It read you as someone who likes to reason things through / wants the short version / sticks to what they said / revises easily (a guess from your wording)"). Neutral chats show the same text as before; no new meters. No Study library entry: the library has no existing entry on commitment or need for cognition to attach it to, and these are a code guess, not a finding about the person.
  - *Offline measurement (`scripts/eval/trait_measure.py`, no model calls; 10 reasoning/assertive and 10 low-effort/revising hand-written transcripts, 20 ordinary controls; moves added or removed against the neutral eligible set of 127 on a fixed mid-conversation board). This checks the code and the false-positive rate on 20 controls written by the same author. It is circular for the positive groups (the transcripts were written to contain the phrases) and says nothing about whether the traits help:*

    | group | transcripts | final traits | moves added | moves removed |
    |---|---|---|---|---|
    | reasoning/assertive | R1 to R10 | 8 of 10 moved a trait, 7 reached a gate (cognition up to 0.9, consistency up to 0.9) | 1 each for those 7 | 0 |
    | low-effort/revising | L1 to L10 | 8 of 10 moved a trait, 4 reached a gate (cognition down to 0.2, consistency down to 0.3) | 1 when cognition fell to 0.3 or below (2 of 10) | 7 each for those 4 |
    | ordinary (control) | C1 to C20, including "I always get up at six", "However, I'm busy today", "I study law at night", "whatever works", bare fillers, a long plain message | 0.5 / 0.5 for all 20 | 0 | 0 |

    Per-transcript values are in the test output. Positive reads fell with the narrower patterns (before: all 20 transcripts moved a trait); the trade is fewer false hits for fewer true ones. Ordinary chat stays neutral on the 20 controls, and eligibility changes only for transcripts whose trait reached a gate. `knowledge/moves.json` is pinned to `scripts/build_moves.py` output by a test.
  - *Not measured:* outcome lift. Whether these levers change stance or the push rate is untested and cannot be tested offline; it needs a live replay run, as with the other persuasion changes.

40. **Library concepts steer move selection through a model read, not a pattern (`backend/app/susceptibility.py`).** Owner, 2026-11-26: "regex is unreliable for inference. We have already proved that" (the trait patterns above fired on "I promised my kid pizza"), and cost is not a constraint. `library.json` topics already reached the writer as reply wording (`library.search`); they had no say in WHICH move is chosen. Now they do, in one place and with the safety layer untouched.
  - *What the model does:* the existing `read_plan` call (no second call) may return `susceptibility: {concept_id, confidence, evidence}`, or null, which is the normal answer. `prompts/read-plan.md` defines each concept with a near-miss "Not:" line.
  - *What code does with the claim:* `concept_id` must be one of six topics (`conformity`, `groupthink`, `sunk_cost`, `loss_aversion`, `obedience`, `reactance`): topics that show in a message, have an honest link to a tactic family, and are not rated "weak". The `evidence` quote must be a stretch of the person's own message (`board.apply_changes`). Confidence under 0.5 (the same line as `suspicion >= 0.5`) is dropped. Anything malformed is dropped, never raised (`ReadPlan.parse` discipline). The model cannot write it through `BoardChanges`.
  - *Where it acts:* only `MoveLibrary.shortlist()`, as `family_bonus`: 0 at confidence 0.5 up to +0.5 at 1.0 on the mapped family (x0.7 for "mixed" topics; reactance also takes up to -0.25 off PERSISTENCE and SCARCITY). `eligible()` runs first and is unchanged, so a bonus cannot make a move legal; with no read, every ranking is identical to before. What has worked on this person (`family_value`) still outranks it.
  - *Timing:* the shortlist is built before `read_plan` (which chooses from it), so a message's read ranks the NEXT turn's shortlist. It is stored on the board (recorded in the BOARD event, so replay works), replaced every turn, and not shown back to the model.
  - *Plan model kept at `zai.glm-4.7`:* live comparison below. It had the best recall and fewest false fires, and the prompt change added no measurable latency (p50 6.4s with and without) and about $0.0003 per call. Kimi k2.5 costs more and fired on innocuous controls; gpt-oss-120b missed over a third of real cases. No spend change is needed. `daily_cap_usd` is already 0.
  - *Live evaluation (`scripts/eval/susceptibility_live.py`, real models over bedrock-mantle, 25 messages that show a concept and 20 controls incl. near-misses such as "Everyone agreed to move the meeting to Thursday", 3 runs each):*

    | plan model | recall | wrong concept | false fires on controls | notes |
    |---|---|---|---|---|
    | zai.glm-4.7 (deployed) | 75/75 | 0 | 0/60 | after one prompt tightening for groupthink; before it, 3/60 on one control ("the group ... debated it properly") |
    | moonshotai.kimi-k2.5 | 75/75 | 0 | 9/60 | fires on plain facts about groups, money and doctors |
    | openai.gpt-oss-120b | 44/75 | 2 | 2/60 | measured with the prompt before the tightening; weakest on groupthink (3/12) |

    When it fired, the shortlist changed every time and the mapped family gained on average 3.3 more moves in the top 10; when it stayed silent the shortlist was identical (0 exceptions).
  - *Not measured / limits:* the corpus is hand-written by the builder, and the groupthink wording was tuned after seeing the one control it failed, so 0/60 is optimistic for unseen phrasing. 5 to 6 messages per concept is small. Outcome lift (does the reordered shortlist move anyone's stance) is not measured and needs a live replay. In the live runs a share of `glm-4.7` calls hit the app's 16s `READ_PLAN_TIMEOUT` when the harness ran 4 to 6 at once (24 of 90 once); this predates the change (the pre-change prompt timed out 0 of 45 at 2 workers, the new one 1 of 45), but it is worth watching in production.
