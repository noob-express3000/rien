# rien — tech

- Backend: Python 3.12 (dev on 3.11), FastAPI + Mangum on Lambda, Pydantic v2 for every contract.
- The engine depends only on the `Provider` and `Store` interfaces (`backend/app/providers.py`, `store.py`).
  `FakeProvider`/`InMemoryStore` for tests and local demo; `MantleProvider` (bedrock-mantle, what is deployed) or
  `BedrockProvider`, with `DynamoS3Store`, for AWS. The models are NOT Claude or Nova (quota 0 in this account); the
  deployed ones are pinned in `infra/cdk.json`.
- Where things live: `engine.py` (shared session/consent/exit/reveal plumbing; no longer the turn pipeline), `engine_v2.py`
  (the only engine now; the per-turn pipeline, the case board, the move shortlist, two drafts), `engine_analysis.py` (record,
  objective, tactic), `engine_reply.py` (write, check, repair, fall back), `safety/` (deterministic policy, import as
  `from app import safety`), `catalogue.py` (vetted objectives, probes, scoring), `reveal_sections.py`/`reveal_v2.py`
  (one function per reveal section). There used to be a v1/v2 engine switch (`ENGINE=v1|v2`); v1 was removed entirely
  (2026-11-24), so `EngineV2` is always what `create_app` builds.
- Frontend: Vite + vanilla TypeScript, no framework (`main`, `frame`, `consent`, `chat`, `reveal`). Set text with
  `textContent` only (see `src/dom.ts`). There are no frontend unit tests; the browser script covers it.
- Infra: AWS CDK in Python (`infra/`). Serverless only: no NAT, no always-on compute, no provisioned concurrency.
- Never log prompts or participant text. Log model id, purpose, token counts, latency only.
- Retries are bounded: at most four drafts per turn, and style costs at most one of them. Prefer a repair in code to a retry.
- Keep behaviour-preserving refactors separate from behaviour changes. To prove a refactor, compare masked event streams or
  reveal output from a scripted FakeProvider session before and after.

## Commands
- Tests: `. .venv/bin/activate && python -m pytest -q`
- Lint: `ruff check backend scripts`; types: `(cd frontend && npm run typecheck)`
- Red-team: `python scripts/run_regression.py` (the safety hook runs it on every save of a safety, engine or reveal file)
- UI end-to-end (needs a built frontend + Chromium): `export PLAYWRIGHT_NODEJS_PATH=$(which node); python scripts/e2e_ui.py` (private HOME, Crashpad off; screenshots to git-ignored `docs/screenshots/e2e/`)
- Lambda bundle: `scripts/build-lambda.sh`; deploy: `cd infra && npx aws-cdk@2 deploy rien --require-approval never`
- Live checks (AWS credentials; `.local/simenv.sh`-style env for the stack outputs): `scripts/simulate.py`, `scripts/live_scenarios.py`
- Do not start long-running dev servers from the agent shell.
- Tests: example-based pytest plus Hypothesis property tests (`backend/tests/test_properties.py`) for the safety filters and
  the event chain. A new safety filter or text transform gets a property (total, idempotent, or monotone), not only examples.
- Custom agent `safety-reviewer` (`.kiro/agents/`): read-only review of a diff against `safety.md`. Run it before merging
  anything that touches `backend/app/safety/`, the consent text or the reveal.
- Concurrency: the AWS account limit (10 concurrent Lambdas, which is also the minimum unreserved pool) is the ceiling; a
  reserved-concurrency cap cannot be set until the account limit is raised.
- Frontend tests: `cd frontend && npm test` runs property-based tests (fast-check on Node's built-in runner, no vitest: its
  dev dependencies carry a critical advisory). The arcade (`mazecore.ts`, `game3d.ts`/Three.js) was removed ("Remove the
  Arcade for now"); `SessionStatus.ARCADE`/`EventType.GAME`/`GAME_MOVE` stay only so older stored records still load.
