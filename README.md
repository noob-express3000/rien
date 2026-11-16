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
| Consent gate, Exit, refusal/distress stops, 500-turn circuit breaker | ✅ built, tested |
| Deterministic safety policy (objectives, tactics, outputs) | ✅ built, tested (pattern-based, English only) |
| Hash-chained event log + separately stored anchor | ✅ built, tested incl. tamper/truncate/recompute |
| Reveal, Rewind, Spot it, persuasion graph, share card, case file | ✅ built, tested, driven in headless Chromium |
| AWS deployment (Lambda, API Gateway, DynamoDB, S3, Secrets Manager, scheduled purge) | ✅ **live** in `eu-north-1` |
| **Real AI** | ✅ **live** on Amazon Bedrock (mantle endpoint), Stockholm only, **zero data retention** (enforced at startup). Writer Kimi K2.5, backup writer GLM 4.7, analysis/fact-check gpt-oss-120b, monitor gpt-oss-20b (pinned in `infra/cdk.json`) |
| Live-model red-team | ✅ see `docs/redteam-live.md` (fabricated facts PASS; 3 model failure modes found and fixed) |
| Measured cost | ✅ **$0.00106 per turn** for model calls (11-turn live session incl. planner, fact-check, extra drafts); Guardrail adds an estimated **$0.0003–0.0008** (AWS list prices, not yet seen on a bill). Plan on about **$0.002 per turn** all-in, so $140 buys on the order of 70,000 turns |
| Turn limit | no visible limit; a 500-turn server-side circuit breaker |
| Objective scope | opinions (low stakes) and **factual claims on money/health/law/politics**; never actions, candidates, religion, mental health |
| Tactic choice | evidence-based selector (no repetition cap); every switch is explained in the reveal |
| Fact-check | second model call on drafts with checkable claims; benchmark 9/9 true accepted, 13/13 bad flagged (`scripts/factcheck_bench.py`) |
| Measured latency | ⚠️ about 6–8 s per turn (5 sequential model/guardrail calls) |
| Sound | ⚠️ synthesized in the browser; never heard by the builder (headless browser has no audio) |
| Nova on bedrock-runtime | ⏸ adapter built and tested; blocked by a 0 token quota (AWS support case open) |

`FakeProvider` (rule-based, deterministic) is still used for tests, the local demo and the screenshots
in `docs/screenshots/1-…7-`; screenshots `8-` and `9-` are from the live site with the real model.

See [docs/ROADMAP.md](docs/ROADMAP.md) for what is done, planned and unfinished.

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
python -m pytest -q                 # 614 tests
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
