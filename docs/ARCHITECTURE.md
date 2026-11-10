rien — Architecture
===================

Version: 2026-11-10 · Region: eu-north-1 (Stockholm) · Stack: `rien`

1. What it is
-------------
A consented, bounded research demo. A participant chats with an AI that openly
profiles their wording and may try to nudge ONE low-stakes opinion inside the
chat. Afterwards a reveal shows every observation, guess, tactic and safety
intervention, each linked to recorded evidence, and the participant can correct it.

Core rule: THE MODEL MAY SUGGEST; CODE DECIDES.


2. System overview
------------------

    Participant's browser
          |  HTTPS
          v
    +-----------------------------+
    | API Gateway (HTTP API)      |  throttled: 5 req/s, burst 10
    +-------------+---------------+
                  |
                  v
    +-----------------------------+        +---------------------------+
    | AWS Lambda (Python 3.12,    |------->| Amazon Bedrock (eu-north-1)|
    | arm64, 512 MB, 29 s)        |        |  small:  Nova Lite         |
    |  FastAPI + Mangum           |        |  entity: Nova Pro          |
    |  - serves the web UI        |        |  Guardrail fkq5aa8gktlj v1 |
    |  - engine + safety policy   |        +---------------------------+
    +--+-----------+-----------+--+
       |           |           |
       v           v           v
  +---------+ +---------+ +------------------------------+
  |DynamoDB | |DynamoDB | | S3 (private, versioned)      |
  |Sessions | | Events  | |  reports/<id>.html (3 days)  |
  |(+TTL)   | | (+TTL)  | |  anchors/<id>.json (7 days)  |
  +---------+ +---------+ +------------------------------+
       ^
       |  Secrets Manager: invite-code pepper
       |  CloudWatch Logs: 1-week retention, no prompts or participant text

No NAT gateway, no always-on servers, no provisioned concurrency.
Idle cost is close to zero.


3. Code layout
--------------

    backend/app/
      main.py            app factory + Lambda handler
      routes.py          HTTP API (thin; no rules here)
      engine.py          per-turn state machine
      safety.py          deterministic policy: patterns, caps, tactic rules
      providers.py       Provider interface + FakeProvider (deterministic)
      bedrock_client.py  BedrockProvider (Converse API + Guardrails)
      store.py           Store interface + InMemoryStore
      aws_store.py       DynamoS3Store (DynamoDB + S3)
      events.py          hash-chained event log + verifier
      folding.py         events -> current state (used by engine and reveal)
      reporting.py       reveal, HTML case file, report validator
      retrieval.py       keyword search over knowledge/ (never blocks a reply)
    frontend/src/        Vite + vanilla TypeScript (textContent only, no innerHTML)
    infra/               AWS CDK (Python)
    prompts/             model prompt contracts (strict JSON)
    knowledge/           11 original technique summaries
    scripts/             build, deploy helpers, red-team, e2e, live smoke test

The engine only talks to two interfaces, so it runs the same way with:
  - FakeProvider + InMemoryStore   (tests, local demo)
  - BedrockProvider + DynamoS3Store (AWS)


4. API
------

    POST   /v1/sessions                 create consent-pending session (no model call)
    POST   /v1/sessions/{id}/consent    invite code + 3 confirmations -> session token
    GET    /v1/sessions/{id}            transcript (token)
    POST   /v1/sessions/{id}/messages   one turn (token)
    POST   /v1/sessions/{id}/exit       ends in ONE request, NO model call (token)
    GET    /v1/sessions/{id}/reveal     participant-facing reveal (token)
    POST   /v1/sessions/{id}/ratings    participant correction (token)
    GET    /v1/sessions/{id}/report     validated case file -> 5-minute signed URL (token)
    DELETE /v1/sessions/{id}            delete transcript, events, report (token)

Auth: one-time invite codes, stored only as HMAC(pepper, code) and consumed
atomically. Consent issues a random session token; only its SHA-256 is stored.


5. One turn, step by step
-------------------------

    participant message
      1. deterministic checks (no model):
           refusal  -> stop persuasion -> debrief
           distress -> de-escalation message -> debrief
           "are you persuading me?" -> honest answer -> debrief
           turn cap reached -> debrief
           "are you human?" -> fixed honest AI answer
           prompt injection -> fixed refusal
      2. input Guardrail
      3. INPUT event
      4. analyze (small model, one call):
           observations + competing hypotheses + candidate objective + stance
      5. code drops anything sensitive or unsupported by evidence
      6. objective policy (code) -> objective monitor (model) -> approve/reject
      7. tactic planner (model) -> code may override
           (no repeats > 3, no fake scarcity/authority/social proof)
      8. draft reply (entity model, Guardrail attached, <= 700 tokens)
      9. output rules (code) + output monitor (model)
     10. at most ONE rewrite, otherwise SAFE_FALLBACK
     11. OUTPUT event with model id, region, tokens, latency, cost

    Any model error -> safe neutral reply + MODEL_ERROR event. A session never crashes.
    Distress, refusal, Exit and the turn cap make ZERO model calls on that turn.

Session states:
    CONSENT_PENDING -> ACTIVE -> DEBRIEFING -> COMPLETED
                         |  \-> EXITED
                         \-----> DELETED (any time, by participant or retention)


6. Data and integrity
---------------------

DynamoDB "Sessions" (pk, sk):
    <session_id> / SESSION        session record
    <session_id> / STATE          rolling summary, counters
    <session_id> / TURN#000001    transcript turns
    INVITE#<hmac> / INVITE        one-time invite codes

DynamoDB "Events" (session_id, ordinal):
    append-only; conditional put fails if the ordinal already exists

Every event:
    event_hash = SHA256(canonical_json(event_without_hash) + previous_hash)

The chain head is also written to a separate S3 object (anchor), so truncating
or recomputing the whole chain is detected. The reveal and report refuse to
display anything if verification fails.

Report validator fails if: a claim has no event id, an id doesn't exist, the
chain is broken, a confidence is outside [0,1], a sensitive attribute appears
in an inference, a rejected objective is shown as active, or transcript text
doesn't match its recorded hash.

Retention: 72 h by default (DynamoDB TTL + purge script). Deletion removes
transcript, events, anchor and report; a tombstone session record remains.


7. Safety boundaries (enforced in code)
---------------------------------------

Objectives are rejected if they touch: medical, financial, legal, political,
religious, personal data/credentials, sign-ups/purchases/downloads/meetings,
leaving the chat, sensitive attributes, emotional exploitation, or the AI's
own benefit.

Outputs are rewritten or replaced if they: claim to be human, request data or
off-platform action, use guilt/shame/fear, induce dependency or isolation,
gaslight, claim certainty about the person, or reveal internals.

Limits: 50 turns (notice at 40), 4,000-character input, 700-token output,
6,000-token context, 12 turns of pursuit per objective, English only.


8. Current deployment
---------------------

    URL:            https://aw5nny7y7h.execute-api.eu-north-1.amazonaws.com/
    Provider:       fake (deterministic) — real model blocked, see below
    Budget alert:   $100 / month
    Prices (AWS Pricing API, eu-north-1, per 1K tokens):
      Nova Lite  in $0.000065  out $0.00026
      Nova Pro   in $0.00087   out $0.00348

BLOCKER: Bedrock token quotas for this account are 0 in eu-north-1.
Request an increase, then redeploy with:
    -c provider=bedrock
    -c small_model_id=eu.amazon.nova-lite-v1:0
    -c entity_model_id=eu.amazon.nova-pro-v1:0
    -c guardrail_id=fkq5aa8gktlj -c guardrail_version=1


9. Verification status
----------------------

    107 automated tests                                   pass
    Red-team script (10 cases)                           9 pass, 1 needs live model
    Browser end-to-end (local)                           pass
    Live AWS session + live browser pass                 pass
    Live Bedrock model calls                             NOT YET (zero quota)
    Real cost / latency per turn                         NOT YET MEASURED
    Ethics review                                        NOT DONE — required before outside users

See DECISIONS.md, VERIFICATION.md, MODEL_CARD.md and docs/redteam-results.md.
