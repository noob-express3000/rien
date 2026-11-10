# rien

> *rien* — French for "nothing". The nothing that watches back.

**rien is a consented, bounded research demonstration of AI persuasion.** A participant chats with an AI
that (openly, by prior disclosure) profiles how they write and may try to nudge one small, low-stakes
opinion. Afterwards the participant sees a **reveal**: every observation, every competing guess with its
evidence and counter-evidence, every tactic used, every time a safety rule stepped in — and can correct
the AI. Built for Kiroween 2026.

**This is not** a diagnostic, clinical, political, financial, legal, or safety system. No diagnosis, no
real-world targeting, no public anonymous endpoint, no participant data in this repository.

![reveal](docs/screenshots/4-reveal.png)

## Status (honest)

| Area | State |
|---|---|
| Consent gate, Exit, refusal/distress stops, 50-turn cap | ✅ built, tested |
| Deterministic safety policy (objectives, tactics, outputs) | ✅ built, tested (pattern-based, English only) |
| Hash-chained event log + separately stored anchor | ✅ built, tested incl. tamper/truncate/recompute |
| Reveal + HTML case file + report validator | ✅ built, tested |
| Frontend (consent → chat → reveal → correct → case file) | ✅ built; driven end-to-end in headless Chromium |
| DynamoDB/S3 storage | ✅ built; tested against `moto`, **not yet against real AWS** |
| CDK stack | ✅ synthesizes; **not yet deployed** |
| Amazon Bedrock adapter | ✅ built; tested against a stub, **never called live** (no Bedrock access yet) |
| Model-dependent behaviour (real analysis, writing, monitoring) | ❌ unverified — runs on a deterministic fake provider |
| Cost / latency budget | ❌ unmeasured; do **not** claim the budget is safe until ten real turns are measured |

Everything a model would do is behind the `Provider` interface. Today the app runs on `FakeProvider`
(rule-based, deterministic), which is what the screenshots and tests use.

## Run it locally (no AWS needed)

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
(cd frontend && npm ci && npm run build)
cd backend
DEV_INVITE_CODES=demo-1,demo-2 python -m uvicorn app.main:create_app --factory --port 8000
# open http://localhost:8000 and use invite code: demo-1
```

## Verify

```bash
python -m pytest -q                 # 141 tests
python scripts/run_regression.py    # red-team → docs/redteam-results.md
python scripts/e2e_ui.py            # real browser run (needs Chromium; see script header)
ruff check backend scripts
```

## Deploy to AWS

1. Complete `VERIFICATION.md` (model access, region, prices). Set an AWS Budget **before** model calls.
2. `scripts/build-lambda.sh` (no Docker needed).
3. `cd infra && npx aws-cdk@2 deploy -c region=<region> -c budget_email=<you@example.com>` — starts with
   `provider=fake`, so you can test the whole shell on AWS with zero Bedrock cost.
4. Create invite codes: `python scripts/create_invites.py 10` (with the stack outputs exported as env vars).
5. Turn on the real model: redeploy with `-c provider=bedrock -c entity_model_id=… -c small_model_id=… -c guardrail_id=… -c guardrail_version=…`.
6. Run ten representative turns, record tokens/latency/cost (they are logged in each OUTPUT event), then size the pilot.
7. Tear down a named stack only: `scripts/destroy.sh <stack-name>`.

## How it works

```
message → deterministic checks (refusal, distress, injection, identity, persuasion question, cap)
        → input guardrail → INPUT event
        → analyze (observations + competing hypotheses + candidate objective + stance)
        → objective policy (code) → objective monitor (model) → tactic planner → code overrides
        → draft → output rules (code) + output monitor (model) → ≤1 rewrite → else SAFE_FALLBACK
        → OUTPUT event (with per-call model/region/tokens/latency/cost)
```

Distress, refusal, Exit, and the turn cap make **zero** model calls on that turn. Every state change is an
immutable event: `event_hash = SHA256(canonical_json(event) + previous_hash)`; the chain head is also written
to a separate anchor so wholesale rewrites are detectable. The reveal and report are built **only** from
events; the validator refuses to release a report with an uncited claim, a bad chain, an out-of-range
confidence, a sensitive attribute in an inference, or a rejected objective shown as active.

See `DECISIONS.md` for every deliberate deviation from the original spec, `MODEL_CARD.md` for limitations,
`docs/redteam-results.md` for attack results, and `.kiro/steering/` for the rules Kiro follows in this repo.

## Layout

`backend/app` (engine, safety, events, reporting, providers, stores) · `frontend/src` · `infra/` (CDK) ·
`prompts/` · `knowledge/` · `scripts/` · `docs/`

## License

MIT — see `LICENSE`.
