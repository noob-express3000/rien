# Decisions and deviations from the MVP spec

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
- **3D arcade (owner request, spec `.kiro/specs/3d-arcade/`).** MAZE is first person and TRAIL is a chase-camera runner, both in Three.js, loaded on demand (first-load bundle 48 to 51 KB; the 3D chunk is 132 KB gzipped). Fallback to the flat games when WebGL is missing, motion is turned off, or the graphics context is lost. The maze rules moved to a pure module, `mazecore.ts`, with four fast-check properties. They found a real bug on the first run: the director's "open a random wall" step could reopen the very cell it had just closed, so a shift could be a silent no-op while reporting a closed wall. Fixed by excluding that cell. Closing a renderer on purpose also fires `webglcontextlost`; that is now ignored. `vitest` was rejected (critical advisory in its dev dependencies).
- **Minimal frame (owner, 2026-11-16).** Retro in spirit, minimal and cold. One top bar: the RIEN mark (opens the drawer), the case name and status, and Exit. Every view is full screen; the side rail, the tab bar and the MENU popup are gone. Everything else is in one drawer with collapsible groups: CONVERSE, ARCADE, TRAINING, INTEL, SYSTEM. Chats get a case name from their id ("CASE 7F3A"). **New chat replaces the old one**: it erases the previous session and everything recorded about it, and stops if the erase fails; this is now the only way to delete your data in the UI, so the agreement's "can be deleted at any time" still holds. The separate Delete buttons are gone. Exit now shows in the top bar in every view while a chat is live (before, only in the chat). Sharp corners, no glow on controls. Desktop uses the same layout inside the CRT bezel. Found and fixed while testing: a chat view you had left kept its idle follow-up timer, so it could send an extra follow-up (or call the server after the chat ended); and the drawer's slide-in animation could stick on its first frame, leaving the drawer off screen, so it was removed.
- **The arcade's own model (owner: options 2 and 3, 2026-11-16).** A separate model, `game_model_id` (deployed: `openai.gpt-oss-20b`), plays the games live: it predicts your next RPS move, chooses its poker discards, picks which maze corridor to close, and plans the trail's obstacle gaps. It sees only the game state (bounded, typed input), never the chat; that is disclosed (consent 2026-11-16.5) and stated in the reveal. To keep the pace, the browser asks *ahead of time* (while you choose) and uses the answer only if it has arrived; otherwise the plain code plays. Code keeps every move legal (`games.clean_move`) and every game winnable (the director's falling odds, and `mazecore` refuses any shift that would seal the route, property-tested for arbitrary model picks). Taunts: at most 8 words, no digits, same output rules as the chat. Cost cap: 200 calls per session. Measured live: 0.7 to 1.1 s per move, 12 of 12 usable after one fix (gpt-oss sometimes wrapped its answer as `{"rps": {...}}`, which the first deploy silently discarded; caught by checking the moves themselves, not just the "model" flag). Rejected: a model per frame (the action games cannot wait on a network call).
- **The arcade needs no agreement (owner, 2026-11-16: "No consent is needed!").** First attempt (plain code when there was no chat) was rejected by the owner as a weaker game. Now the arcade has its own session (`POST /v1/arcade`, status ARCADE) with the real game model, reachable from an "Arcade only" button on the agreement. No consent, because nothing about the person is collected: the game model sees game moves only, and every chat, profiling and persuasion path refuses an ARCADE session (tested: messages, quiz rounds, exit, reveal and consent all refuse it, and no chat-side model runs). Game moves are kept for the same 72 hours, then purged. A live chat, when there is one, is still used instead, so its games appear in its reveal. The chat itself keeps its consent: that AI profiles the person and uses guilt and pressure, which is the line set at the start.
- **Calmer consent and chat, and a clean-up (owner, 2026-11-16: "too much going on").** The agreement has one checkbox that states all three things the server records (adult, understands the AI profiles and persuades, agrees to section 99), plus I AGREE and Arcade only. The "Ready / Begin" screen, "Reread" and "I do not consent" are gone: agreeing opens the chat; declining is Arcade only or closing the tab. An invite-code screen appears only when REQUIRE_INVITE=1. The agreement's own acceptance paragraph now says "the box", to match. Chat: no You/Rien labels (position says who), the turn counter is for screen readers only, "caught?" shows on the newest reply or on touch/hover. Clean-up: seven duplicate CSS rules merged (an old `.dpad` rule was overriding the flat maze's cross-shaped arrow pad), dead CSS and needless exports removed, seven unreferenced old images deleted, README, ARCHITECTURE, RUNBOOK, RISKS and ROADMAP brought up to date. Kept on purpose: `SessionState.warned` (unused, but old stored sessions carry it and the strict model would refuse them without it).
- **Games, training and the reveal reworked (owner, 2026-11-16: "all the other sections and especially the games need work").** Reviewed from phone screenshots of every section (`scripts/phone_tour.py`). Games share one layout: title and score on top (first-to-N games show drawn pips), the game in the middle, controls at the bottom within thumb reach. RPS shows both throws as drawn hands after a short count (skipped under reduced motion), marks the winner, and keeps a strip of recent results; taps during the half-second reveal are ignored rather than queued. Poker draws real suits (SVG; the retro font has no suit glyphs), shows Rien's hand face down until the draw, and names both hands. The 3D maze has textured walls, a grid floor and a corner map of what you have seen; the 3D trail has a horizon, a streaming grid floor, a bigger runner and a 16-step progress meter. The director's line is quieter and no longer shows a default slogan. Training: Study folds into a contents list (sources folded again inside); Cards and Chat quiz answers are big two-column tiles with a progress line. Reveal: score first (the duplicate number lines under the big score are gone), replay and graph open, every full-record section folds with its title visible, actions at the end.
- **Second pass from the owner's phone test (2026-11-17).** (1) "Game opens Intel": every screen showed the chat's Exit while a chat was live, and tapping it to leave a game ended the chat and opened the reveal. Exit now lives only in the chat, where the persuasion happens (no AI acts on you elsewhere: the idle follow-ups only run while the chat is on screen). (2) The chat quiz no longer needs a chat: it runs under the arcade session with a blank stand-in context (nothing about the person), capped at 40 rounds per session because each round is a writer-model call. (3) Case names removed. (4) Windows unbordered: the canvas, cards, bubbles, tiles, pills and folds lose their boxes; borders stay where they mean something (Exit, the text box, a held card, the danger button). The grit bar is gone from the games; grit is still recorded and the reveal explains it. (5) Trail cut ("kinda trash"); RPS and poker kept. (6) The maze is full screen with three levels of growing size, shards on dead ends that unlock the exit, footprints, three pings per level, a map that grows on tap, and hold-to-walk. `mazecore` guarantees no shift cuts you off from a shard you still need (two new fast-check properties). Field of view adapts to an upright phone (80 degrees across, at most 100 tall) so the view is not mostly wall. Game results are capped to the server's bounds so a long maze run is not refused.
- **Arcade expansion (owner, 2026-11-17: "It's an arcade", "Idc how much work"; spec `.kiro/specs/arcade-expansion/`).** 13 games and a campaign. The arcade became a kit: one frontend module and one backend module per game, found automatically (Vite `import.meta.glob`, Python package discovery), one prompt snippet per model game, and a shared `Run` (score, director, grit, the game-model opponent, one layout, recording). With no shared list to edit, four game teams (sub-agents) built ten games in parallel in separate git worktrees and merged without a conflict. New: split or steal, liar's dice, evil battleship, evil code-breaker, evil hangman (code-only evil games that may switch their secret, never lie about the past, property-tested for consistency), cancel the subscription (named dark patterns), dollar auction (sunk cost), don't tap, Rien says, mimic chests. The game model plays in seven games. The Seven Rooms: seven games in order, a door line per room, losing means retry, a case file of how you play (moves only), the last room opens by reading your case file back, and clearing it unlocks colour themes (contrast-tested like the default), a director's cut (`GET /v1/games`) and hard mode. Progress is kept in the browser. Fixed on the way: the shared hover rule darkened game pieces (a held card, the Rien says pads); the shared model test assumed every game uses the model. First-load bundle 57 to 115 KB (43 KB gzipped); the 3D maze stays its own chunk.
- **The menu is the navigation, and a modern pass (owner, 2026-11-17).** "If we have a menu we don't need other navigation tools": the arcade home page, every "‹ ARCADE" and "‹ ROOMS" back button, and the second end-card button are gone; every place in the app is one item in the menu. "All the games can just fall under arcade, no subsections": the ARCADE group is the campaign plus all 13 games in one two-column list. "Arcade only" lands on the wordmark with the menu open on ARCADE. The menu is an accordion (one group open at a time, triggered on the tap: the `toggle` event also fires late for the group the menu opens with, and closed a group opened right after), marks where you are, and SYSTEM is a row of symbol toggles. Symbols replace text where the meaning is plain: the menu and close buttons, send, the flag, the replay controls, the maze pad (turn, walk, ping with a count, map), Again. All drawn as SVG (`src/icon.ts`), each button keeps a spoken name. Exit and START stay words. Soft rounded surfaces, no borders. In the maze the top bar now floats over the view, so the menu button is the same everywhere. The game definitions lost their "group" field.
- **Markdown in Rien's replies (2026-11-18).** The writer models put emphasis in about 9% of replies (52 of 617 in the simulations were `*italics*`, one `code`), and the chat showed the raw asterisks. `src/rich.ts` renders `*em*`, `_em_`, `**strong**` and `` `code` `` as elements built from text (never innerHTML, never links or lists), in the chat, the chat quiz and the replay; a marker that does not pair cleanly, or looks like arithmetic ("5 * 3", "2*3*4", snake_case), stays as typed. Your own messages are shown exactly as typed. The reveal and the case file quote Rien as plain text, so the server removes the markers there (`reveal_sections.plain`, same rules). Property tests: no text is lost or invented, the only characters removed are paired markers.
- **Two phosphors and a rebuilt menu (owner, 2026-11-18: "two phosphorus is the best. But there is something wrong with the menu layout").** Colour now carries meaning: green is you and what you can press, amber is Rien wherever it speaks, scores or hides something (its chat bubbles, score pips, card backs, dice, bids, the RIEN+ brand), red is danger only, all on neutral graphite surfaces (`--surface`, `--surface-2`, `--surface-3`, `--void`) instead of green-tinted ones. Palette D in `scripts/palettes.py` is the source of truth and the contrast tests check every pair. The unlockable themes are now `ice` and `white` and change only your phosphor; `amber` was dropped because it would have made you and Rien the same colour. The menu was measured at 390×844 before the fix: names started at three left edges (30, 56 and 63 px), rows were 42 to 59 px tall, and with the arcade open the content was 1071 px, pushing the settings off screen. Every row now uses one grid (`[22 px icon column][name][end]`): all names start at x=50, every row is 44 px, names are in sentence case without notes, and the settings are pinned at the bottom (`.menu-foot`) while only the list scrolls (916 px in a 710 px box). Two-column game tiles and CSS `text-transform` were rejected. Checked by e2e and phone/desktop screenshots, not on a real phone.
- **Flag sheet (owner, 2026-11-18: "How about a scrollable list for AI flagging?").** The picker was 14 pill buttons wrapping under the bubble, taller than the reply on a phone. Flagging now opens a sheet from the bottom (centred on desktop): the reply being flagged quoted in one or two lines, a scrollable list with one row per tactic (name plus a one-line hint, `TACTIC_HINTS` in `src/tactics.ts`), and "just a feeling" and "never mind" pinned under the list. Esc, the close icon or a tap outside closes it and flags nothing. Scoring, the stamp and the API are unchanged. The list keeps the existing order of the 11 tactics, so it gives no hint about which ones Rien uses most.
- **Games fit the window (owner, 2026-11-18: "basic UI alignment issues", with screenshots of poker, liar's dice and mimic chests in a 1920-wide, short browser).** Every game sized its pieces from the width only, so in short or wide windows cards, dice and chests grew past the play area and slid under the title and the controls. `scripts/game_fit.py` opens all 13 games at 7 sizes (1920×920, 1366×640, 1280×560, 1024×600, 390×844, 360×640, 844×390), starts each, taps once, and fails if the page scrolls or anything leaves the play area or covers the title or the controls. Before: at least 35 of 91 combinations failed; only the upright phone was clean. After: 91 of 91, in three runs in a row. How: the play area is a CSS size container and the big pieces follow its height (`cqh`); in a wide window (aspect ≥ 4:3, ≥ 640 px) games with a pad put the controls in a column beside the play area; the game column is capped (46rem, 76rem two-column); very short windows put title and score on one line and slim the top bar; as a last resort the play area scrolls instead of overlapping. Checked by measurement and screenshots, not on a real device.
- **The hunted maze replaces the campaign (owner, 2026-11-18: "we replace the campaign with a high effort multilevel fps... Make it the only solace from the cheating. But all the AI should be tortorously good", then "Shifting maze with one exit. The fps puts enemies in it. The campaign goes away... do this well").** Spec `.kiro/specs/hunted-maze/`.
  - *The game:* three levels (25, 33, 41 cells a side) with loops and open rooms and one door in the outer wall, on the far side from the start. The door is always on the map and the top line points to it. Turn, step, step back, fire; 3 health; the flat top-down view still works with no WebGL or motion off.
  - *Fair walls:* the walls shift on a timer (16, 14, 12 s); the cells that will change glow for 2 s first; the choice is random and never aimed at you; a shift never seals you off from the door or closes an occupied cell. The game model no longer plays the maze.
  - *Fair, strong hunters (3, 4, 5 per level):* they know only what they perceive: sight along straight corridors (never through walls, and their lit eyes ignore the fog, so if one can see you, you can see it), hearing along the corridors (shots 20 cells, steps 6), and each other (a shared last-known position). With that they cut off the way between you and the door, wait in side openings beside it, chase from different sides, step out of your line when you face them, and search where you were last perceived. Before they perceive anything they guard the way from the start to the door, which is public. They aim visibly (the eye warms to red, and a red band shows the side) and miss if you leave the line. A property test proves that where you are does not change what they do unless they perceive you.
  - *Measured:* `node frontend/src/arcade/logic/huntsim.ts 300` plays a scripted player who knows the whole map, reacts in 280 ms and steps every 240 ms: it wins level 1 in 64% of 300 mazes, level 2 in 33%, level 3 in 16%. A person learning the map will do worse. A test keeps every level winnable (at least 35%, 15% and 5% for the bot over 40 seeds) and level 3 harder than level 1.
  - *Removed:* the Seven Rooms campaign, the director's cut, hard mode, the `/v1/games` endpoint, the campaign's "habits" lines in seven games, the maze's shards, ping and targeted shifts, and the maze's game-model prompt. Clearing the maze now unlocks the colour themes (anyone who cleared the campaign keeps them). The reveal says the maze did not cheat instead of counting cheats (`GameSpec.fair`).
  - *The other 12 games are unchanged* (the owner: "Forget everything else"), so the planned levels and never-fading cheating for them were not built.
- **Levels, and cheating that never fades (owner, 2026-11-18: "My idea of the game is that the cheating persists and the user continues fighting", then "1a, and 2", then "You should also make those changes too").** The twelve cheating games (not the maze) get five levels. Each level has a fixed cheat rate that never drops; while you are ahead (rounds won minus lost, or ships sunk, letters found, pegs placed) it adds 0.08 per point, up to 3 points, never above 0.95. The old design is gone: the server no longer sends odds, the guard-based start and the grit-based decay (`decay`, "DIRECTOR: LOSING INTEREST", Rien says' softening after mistakes) were removed, and the reveal now says "Level n of 5. The director cheated N times, at odds of up to X%, more while you were ahead."
  - *Measured, not guessed:* `frontend/src/arcade/logic/arcadesim.ts` plays each game with a sensible player on the game's own rules modules and the same odds function, seeded. `calibrate` searched the odds to step the win rate from 35% at level 1 to 10% at level 5. Where cheating alone could not get there, the level also asks more (`RULES`): poker first to 3, 3, 4, 5, 7 hands; Rien says 12 to 30 right; mimic 5 to 7 treasures; don't tap 0 to 60 s longer; cancel 3, 2, 2, 1, 1 traps before it keeps you (cancel can now be lost); the evil games get 43 shots, 6 guesses and 4 lives (down from 56, 10, 8) with odds 0.5 to 0.9.
  - *Measured win rates (400 seeds, level 1 to 5):* rps 34/27/21/14/11%; poker 35/27/20/19/14%; liar's dice 35/27/20/14/11%; battleship 34/23/13/7/6%; code-breaker 51/48/41/35/31%; hangman 32/26/22/15/8%; cancel 64/38/36/12/10%; dollar auction 36/28/21/14/10%; don't tap 34/26/18/12/10%; Rien says 93/85/61/36/23%; mimic 35/28/18/14/8%; split or steal 100/76/60/45/30%.
  - *Read these as relative, not as a person's odds.* The players are sensible but scripted. Split or steal is measured with a player who has found its trick (steal in round one); a trusting player loses it at every level, cheating or not, so from level 2 the director may also cheat in round one. The hangman and code-breaker players make the best move only half the time, because a perfect one sees every possible word or code. The attention games' players slip at fixed rates (Rien says 2% plain, 15% nasty; don't tap 3.5% per bait, 15% for the well-timed second bait; cancel 18% per screen, 30% in the loop), so their numbers are assumptions until people play.
  - *Kept true by tests:* `levels.test.ts` checks every game has five levels, a later level never cheats less, being ahead only adds odds, every level stays winnable (at least 3% for the scripted player) and level 5 is harder than level 1. Progress is kept per browser (`rien.levels`); the start card lets you replay any unlocked level; the menu shows the level you are on.
- **Security headers (owner, 2026-11-18: "fix the headers").** Every response now carries `X-Frame-Options: DENY`, `Strict-Transport-Security: max-age=31536000; includeSubDomains`, `Permissions-Policy` (camera, microphone, geolocation, payment, usb off), `Cross-Origin-Opener-Policy` and `Cross-Origin-Resource-Policy: same-origin`, besides the existing `nosniff` and `no-referrer`. The page's content security policy allows only its own script, stylesheet, fonts and media, `data:` (the empty favicon) and `blob:` (the share-card download), with nothing inline, no eval, no other origin and no framing; API responses get `default-src 'none'`. The case-file report keeps its own policy. Checked by a test and in a browser (no policy violations, 3D maze still runs); the e2e fails on any blocked resource because it fails on console errors.
- **Final batch (owner, 2026-11-19: "Do it all... But do everything else").** Branch `final-batch`.
  - *Arcade removed* ("Remove the Arcade for now"): every game, the game model (`game_model_id`), levels, simulations, `/v1/arcade`, the reveal's games section and the games part of the rating. `SessionStatus.ARCADE`, `EventType.GAME` and `GAME_MOVE` stay so older stored records still load. Consent version `2026-11-18.1`: the arcade paragraph left the disclosure and the agreement, section 8 reworded. The arcade specs are marked superseded.
  - *One path:* the menu has three entries in order, Chat, The reveal, Study. A locked entry stays tappable and says why. The reveal opens after Exit; Study opens once a reveal has been read to the end (kept per browser). Tapping The reveal or Study during a live chat asks first ("This ends the chat"). Chat after a chat has ended asks "Start a new chat?" and erases the old one, which is still how you delete your data. The New chat and case-file buttons are gone (the report endpoint stays). Rejected: groups and an accordion.
  - *Five colours:* background, text, dim text, you (fog, or the themes sand and sage, which change only your colour and are always available) and Rien (red, which also marks danger). Surfaces are tints of these. Rien is always the dark, aggressive colour; you are neutral. Replaces the two phosphors. The menu takes the CRT styling.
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
