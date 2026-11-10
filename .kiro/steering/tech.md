# rien — tech

- Backend: Python 3.12 (dev on 3.11), FastAPI + Mangum on Lambda, Pydantic v2 for every contract.
- The engine depends only on the `Provider` and `Store` interfaces (`backend/app/providers.py`, `store.py`).
  `FakeProvider`/`InMemoryStore` for tests and local demo; `BedrockProvider`/`DynamoS3Store` for AWS.
- Frontend: Vite + vanilla TypeScript, no framework. Set text with `textContent` only (see `src/dom.ts`).
- Infra: AWS CDK in Python (`infra/`). Serverless only: no NAT, no always-on compute, no provisioned concurrency.
- Never log prompts or participant text. Log model id, purpose, token counts, latency only.
- No automatic retries beyond the single allowed rewrite.

## Commands
- Tests: `. .venv/bin/activate && python -m pytest -q`
- Lint: `ruff check backend scripts`
- Red-team: `python scripts/run_regression.py`
- UI end-to-end (needs a built frontend + Chromium): `python scripts/e2e_ui.py`
- Lambda bundle: `scripts/build-lambda.sh`; synth: `cd infra && CDK_OUTDIR=cdk.out python app.py`
- Do not start long-running dev servers from the agent shell.
