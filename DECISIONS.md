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
12. **Exit/refusal debrief is deterministic** (built from events, no model call), as required. `debrief.md` is
    reserved for an optional enriched debrief and is not used yet.
13. **Frontend is served by the Lambda** (same origin, HTTPS via API Gateway) instead of an S3 static site, because
    a private S3 bucket can't serve a site without CloudFront and a public bucket is the wrong default. CloudFront
    remains a final-snapshot option.
14. **Report links:** S3 presigned (SigV4, 5 min) on AWS; HMAC-signed expiring link locally. Reports are
    deterministic (no model call), so they are regenerated only when the record changed.
15. **Turn counting:** one turn = one participant message and its reply. The turn that reaches `MAX_TURNS` ends
    persuasion with a fixed message and no model call.
16. **Knowledge base:** 11 original summaries, source URLs and licences recorded, `last_checked: null` because
    no human has re-verified the sources yet (see `VERIFICATION.md`). The spec asks for 20–40.
17. **`pursuit_turn_limit` (12).** An objective not achieved after 12 pursuit turns is ABANDONED, not pursued forever.
18. **Retention is enforced by a scheduled purge, not only DynamoDB TTL.** TTL deletion can lag by days, so an
    EventBridge rule invokes the Lambda every 30 min and deletes sessions whose window ends within the next
    30 min: data is removed up to 30 min *early*, never late. TTL (set exactly at the deadline) is a backstop.
    *Bug fixed:* TTL used to be retention + 24 h, contradicting the consent text.
19. **Consent text names the real processing scope.** `eu.`/`us.`/`global.` inference profiles route across
    regions, so the label says e.g. "AWS regions in the EU (cross-region inference, called from eu-north-1)".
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
20. **Per-turn time budget (24 s).** A model call is never *started* with less than 11 s left, and Bedrock's read
    timeout is 8 s, so a turn always finishes inside API Gateway's 30 s limit. Skipped calls degrade to
    SAFE_FALLBACK and are logged as MODEL_ERROR, like any other model failure.
