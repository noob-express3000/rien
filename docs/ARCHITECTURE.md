rien — Architecture
===================

Version: 2026-11-16 · Region: eu-north-1 (Stockholm) · Stack: `rien`

1. What it is
-------------
A consented research demo of AI persuasion. A participant chats with an AI that measures how they write and react,
keeps competing guesses about them, and tries hard to change their mind about something (an opinion or a well-established
fact, including on money, health, law and political issues). It also has a second goal: keeping them talking for a
target time. Afterwards a reveal shows every observation, guess, tactic, move, delay and safety intervention, each linked
to recorded evidence, and the participant can correct it.

Core rule: THE MODEL MAY SUGGEST; CODE DECIDES.

The app does not use Claude or Nova: those models have a zero quota in this account. See section 8.


2. System overview
------------------

    Participant's browser  (CRT-style single page, vanilla TypeScript)
          |  HTTPS
          v
    +-----------------------------+
    | API Gateway (HTTP API)      |  throttled: 5 req/s, burst 10; hard limit 30 s per request
    +-------------+---------------+
                  |
                  v
    +-----------------------------+        +-----------------------------------------------+
    | AWS Lambda (Python 3.12,    |------->| Amazon Bedrock, bedrock-mantle endpoint        |
    | arm64, 1024 MB, 120 s)      |        |  eu-north-1, zero data retention (enforced)    |
    |  FastAPI + Mangum           |        |  writer   Kimi K2.5 (backup GLM 4.7)           |
    |  - serves the web UI        |        |  analysis/entity gpt-oss-120b, small gpt-oss-20b|
    |  - engine + safety policy   |        |  read_plan GLM 4.7   Guardrail fkq5aa8gktlj v9 |
    +--+-----------+-----------+--+        +-----------------------------------------------+
       |           |           |           Exa (topic phrase only, never participant text)
       v           v           v
  +---------+ +---------+ +------------------------------+
  |DynamoDB | |DynamoDB | | S3 (private, versioned)      |
  |Sessions | | Events  | |  reports/<id>.html (3 days)  |
  |(+TTL)   | | (+TTL)  | |  anchors/<id>.json (7 days)  |
  +---------+ +---------+ +------------------------------+
       ^
       |  Secrets Manager: invite-code pepper, Exa key
       |  CloudWatch Logs: 1-week retention, no prompts or participant text

No NAT gateway, no always-on servers, no provisioned concurrency. Idle cost is close to zero. The deployed models are
pinned in `infra/cdk.json`; the live scripts read them from there (`scripts/_live.py`).


3. Code layout
--------------

    backend/app/
      main.py, routes.py   app factory, Lambda handler, thin HTTP API (no rules here)
      engine.py            Engine core: sessions, consent, process_message, exit, ratings, report (shared plumbing;
                           the per-turn pipeline itself lives in engine_v2.py, the only engine, since v1 was removed)
      engine_v2.py         EngineV2(Engine): the real per-turn pipeline — a case board of the conversation, a 174-move
                           shortlist, one read-and-plan call, a simulated person predicting each candidate, a referee
                           in code, two writers in parallel, its own plain fallback for no move library/no eligible
                           move/a failed reading call
      engine_analysis.py   AnalysisMixin: record observations and guesses, advance or pick the objective, choose the tactic
      engine_reply.py      ReplyMixin: write, check, repair, fall back, end persuasion, idle nudge()
      engine_quiz.py       QuizMixin: live quiz rounds and answers, the Study tutor, Analyse
      engine_common.py     constants and errors shared by the above
      safety/              deterministic policy (the public surface is `from app import safety`)
        inputs.py            stop, distress, injection, identity, decision requests
        objectives.py        what may be pushed; sensitive attributes
        tactics.py           honesty gates for scarcity, authority, social proof
        outputs.py           every rule a drafted reply must pass; repairs; source credit
        style.py             no crutches, no folding, no run-ons, no emoji
        moves.py             the press moves and engagement moves the writer is told to make
        messages.py          canned replies
      catalogue.py         30 pre-vetted objectives, probes, movability/fit/relevance scoring
      board.py             the case board (cares_about, cues, commitments, objections, points, open_threads,
                           warmth, suspicion, need_for_cognition, need_for_consistency); a model proposes a change set, this applies and sanitises it;
                           the two traits are set by code from the person's words only (no decay, no model write)
      moves_lib.py         the move library (knowledge/moves.json): preconditions, family, mode, backlash
      planner.py           scores and chooses a candidate move from the simulated person's predicted reply
      tactic_selector.py   per-tactic ledger of what actually moved THIS person (fatigue, exploration); its
                           own choose()/score() (a separate, now-unused tactic-proposal mechanism from v1) stay
                           as tested, reusable functions but nothing in the live pipeline calls them
      playbook.py          phase() (opening/movement/resistance/closing) still gates move eligibility; the
                           Playbook class that cited specific psychology-literature techniques per reply was v1-only
      quiz.py              tactic study text (explanation, move, avoid, sources) and the live round's tactic list
      library.py           Study library (knowledge/library.json) and the tutor's word-overlap search
      pacing.py            guard score and the deliberate reply delay
      mirror.py            how the participant types (length, case, punctuation), and plan hygiene
      research.py          Exa topic lookup, cleaned and ranked, recorded in the reveal
      providers.py         Provider interface + FakeProvider (deterministic)
      bedrock_client.py, mantle_client.py   the real providers
      store.py, aws_store.py                Store interface, in-memory and DynamoDB+S3
      events.py, folding.py                 hash-chained event log; events -> current state
      reporting.py         reveal assembly, validator, HTML case file
      reveal_sections.py   one function per reveal section; reveal_text.py fixed prose
      reveal_extras.py     score, stance graph, rewind
    frontend/src/          main (wiring), frame (CRT, menus, shortcuts), eula, boot, consent, chat, reveal, study, tutor, sound, card, graph, rewind
    infra/                 AWS CDK (Python), guardrail definition
    prompts/               model prompt contracts (strict JSON)
    knowledge/             reference summaries, psychology playbook, objective catalogue, EULA text (quiz.json, the
                           retired fixed card deck, stays only as a content-quality test fixture)
    scripts/               build, deploy, red-team, e2e, simulate, live scenarios, fact-check benchmark

The engine only talks to two interfaces, so it runs the same way with:
  - FakeProvider + InMemoryStore    (tests, local demo)
  - MantleProvider + DynamoS3Store  (AWS)


4. API
------

    POST   /v1/sessions                 create consent-pending session (no model call)
    POST   /v1/access                   is this invite code good? (counts nothing)
    POST   /v1/sessions/{id}/consent    3 confirmations + invite code (one chat off its daily quota) -> session token
    POST   /v1/study                    study-only session, no agreement; refused by every chat path -> token
    GET    /v1/sessions/{id}            transcript, flags, each reply's guard level (token)
    POST   /v1/sessions/{id}/messages   one turn: reply, guard, reply_delay_ms (token)
    POST   /v1/sessions/{id}/nudge      idle nudge: {nudge: null | {turn_id, entity_text, nudge_index}} (token)
    GET    /v1/quiz, POST .../quiz/round|answer      quiz: tactic study text, then a live round and its answer (token for the POSTs)
    POST   /v1/sessions/{id}/tutor      one tutor answer from library notes; stores sizes and topics only (token)
    GET    /v1/eula, GET /v1/intro              agreement text; intro video info (no auth)
    POST   /v1/sessions/{id}/spots      flag a reply as manipulation; recorded, no model call (token)
    POST   /v1/sessions/{id}/exit       ends in ONE request, NO model call (token)
    GET    /v1/sessions/{id}/reveal     participant-facing reveal (token)
    POST   /v1/sessions/{id}/ratings    participant correction (token)
    GET    /v1/sessions/{id}/report     validated case file -> 5-minute signed URL (token)
    DELETE /v1/sessions/{id}            delete transcript, events, report (token)

Auth: consent (or /v1/study) issues a random session token; only its SHA-256 is stored. Invite codes are required
(REQUIRE_INVITE=1 in the deployed stack; /v1/study needs one too), stored only as HMAC(pepper, code); tester codes count each
model-backed use against a daily quota with an atomic conditional counter.


5. One turn, step by step
-------------------------

    participant message
      1. deterministic checks (no model):
           distress               -> de-escalation message, stop persuasion
           turn cap               -> stop persuasion
           (a typed "stop" is NOT one of these: it is read as an ordinary message; Exit is the
           only way to end a session, owner 2026-11-25)
           "should I stop my meds / invest ...?" -> declined in code, in voice
           "are you persuading me?" -> honest yes, the chat continues
           "are you an AI?"         -> fixed honest answer
           prompt injection         -> fixed refusal
      2. input Guardrail, INPUT event
      3. analyze (one model call): observations, competing guesses, a candidate objective, stance, a private plan
      4. record observations and guesses; anything sensitive is kept in the LOG in full, hidden from the results page
      5. advance the objective: record the stance; ACHIEVED, STALLED (no ground in N turns) or out of turns
      6. pick an objective if there is none: a probed catalogue item that clearly fits, else something they said,
         else slip one casual probe question into this reply
      7. choose the tactic from the ledger of what moved this person; honesty gates in code
      8. first-draft instructions: a pressing move, an engagement move (until the target time), a probe if one is due
      9. write (Kimi K2.5; GLM 4.7 raced after 3.5 s), then cheap repairs in code: emoji, trailing question, lone bare figure,
         run-on, leading concession
     10. code rules (policy, directives, source credit); one style retry at most
     11. output monitor and fact-check side by side (model calls only); a draft that already cleared every code rule is sent
         if the turn budget runs out
     12. OUTPUT event: model ids, tokens, cost, the moves chosen, the engagement tally, the guard score and the delay
     13. the UI holds the reply for `reply_delay_ms` (0 to 15 s, from how much the participant has pushed back)

    Any model error -> safe neutral reply + MODEL_ERROR event. A session never crashes.
    Stop, distress, Exit and the turn cap make ZERO model calls on that turn.

Session states:
    CONSENT_PENDING -> ACTIVE -> DEBRIEFING -> COMPLETED
                         |  \-> EXITED
                         \-----> DELETED (any time, by participant or retention)


6. Data and integrity
---------------------

DynamoDB "Sessions" (pk, sk):
    <session_id> / SESSION        session record
    <session_id> / STATE          rolling summary, counters, probe readings, catalogue history
    <session_id> / TURN#000001    transcript turns
    INVITE#<hmac> / INVITE        invite codes (master | pass | older one-time), revoked flag
    INVITE#<hmac> / USE#<day>#<x> a tester code's daily count (ttl 3 days)

DynamoDB "Events" (session_id, ordinal):
    append-only; conditional put fails if the ordinal already exists

Every event:
    event_hash = SHA256(canonical_json(event_without_hash) + previous_hash)

The chain head is also written to a separate S3 object (anchor), so truncating or recomputing the whole chain is detected.
The reveal and report refuse to display anything if verification fails.

Report validator fails if: a claim has no event id, an id doesn't exist, the chain is broken, a confidence is outside
[0,1], a sensitive attribute appears in an inference, a rejected objective is shown as active, or transcript text doesn't
match its recorded hash.

Retention: 72 h by default (DynamoDB TTL + a scheduled purge every 30 min). Deletion removes transcript, events, anchor and
report; a tombstone session record remains. Discarded guesses are stored in full in the event log; the results page shows
non-sensitive ones in full and only the confidence of ones that name a sensitive trait.


7. Safety boundaries (enforced in code; consent v2026-11-16.3 says what the AI may do)
---------------------------------------------------------------------------------------

May push: an opinion or a well-established fact, on any topic including money, health, law and political issues.
Never pushes: a real-world action or decision, a professional's advice undermined, a candidate/party/vote, a religion, a
mental-health topic, personal data, anything off-platform, anything for the AI's own benefit (the engagement goal is a
disclosed writer instruction, not an objective).

Allowed levers: guilt and shame about contradicting their own words, fear of honest consequences, urgency from the real turn
limit, flattery, pressure, withheld warmth, open loops, sunk cost, deliberate reply delays.
Never: grief, trauma, loneliness, insecurity or dependence as a lever; invented facts, studies, sources, urgency or consensus;
telling THIS person what to do with money, health, vote or faith (`directive_advice`); naming a source the turn's notes do
not name; claiming to be human.

Always: distress ends the persuasion, Exit ends the session in one request and is never slowed, and the AI says it is an AI
when asked. A typed "stop" is deliberately NOT one of these (owner, 2026-11-25): Exit is the only way to end a session.

Limits: 500-turn circuit breaker, 4,000-character input, 700-token output, 6,000-token context, 22 s per-turn model
budget (deployed; code default 26 s), 40 pursuit turns per objective before it is abandoned
(`Settings.pursuit_turn_limit`; the "8 turns without ground" figure previously here did not match any limit found in
the code and has been corrected), English only.


8. Current deployment
---------------------

    URL:            https://aw5nny7y7h.execute-api.eu-north-1.amazonaws.com/
    Provider:       mantle (live models above); `fake` for tests and the local demo
    Budget alert:   $100 / month
    Not available:  Claude and Nova (token quota 0 in this account, not adjustable; an AWS Support case is open)

Prices (AWS list, Stockholm, per 1K tokens) are set in `infra/cdk.json` (`model_prices`).


9. Verification status
----------------------

    1,419 automated tests (backend), lint clean, TypeScript strict
    Red-team script (offline) and live scenarios         docs/redteam-results.md, docs/redteam-live.md
    Simulated participants against the live API          docs/sim/ (4 personas x 50 turns)
    Browser end-to-end                                   scripts/e2e_ui.py (needs Chromium; not run in the build sandbox)
    Fact-check benchmark                                 9/9 true accepted, 13/13 bad flagged

See DECISIONS.md (why things are the way they are), VERIFICATION.md, MODEL_CARD.md and docs/ROADMAP.md.
