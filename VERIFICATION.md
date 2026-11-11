# Verification log

Date checked: 2026-11-10. This file records what was **actually checked** and what was **not**.

## Checked in the build sandbox

| Item | Result |
|---|---|
| AWS identity | `sts:GetCallerIdentity` OK — account `920725278007`, role `KIRO` |
| Default region | `us-east-1` |
| `bedrock:ListFoundationModels` (us-east-1, eu-west-1) | **AccessDenied** — the role has no Bedrock permissions |
| `bedrock:ListGuardrails` | **AccessDenied** |
| `budgets:ViewBudget` | **AccessDenied** |
| `af-south-1` | STS token rejected (`UnrecognizedClientException`) — region is probably not enabled for the account |
| CDK synth | OK (`infra/`), no NAT gateway, on-demand DynamoDB |

## Update 2026-11-10 (after IAM changes)

| Item | Result |
|---|---|
| Bedrock list models / inference profiles (`eu-north-1`, `us-east-1`) | OK |
| Guardrails in `us-east-1` | **Blocked by an organisation SCP** (`o-l82njmb380`), cannot be fixed in this account |
| Chosen region | **`eu-north-1` (Stockholm)**, using `eu.` inference profiles so traffic stays in the EU |
| Guardrail | Created: `fkq5aa8gktlj`, version `1` (`eu-north-1`) |
| Budget | `My Monthly Cost Budget`, $100 |
| Models chosen | small `eu.amazon.nova-lite-v1:0`, entity `eu.amazon.nova-pro-v1:0` |
| Prices (AWS Pricing API, eu-north-1, standard on-demand, per 1K tokens) | Nova Lite in $0.000065 / out $0.00026; Nova Pro in $0.00087 / out $0.00348 |
| **Live model call** | **FAILED: `ThrottlingException: Too many tokens per day`.** Service Quotas show **0** tokens/day and tokens/min for Nova Lite and Nova Pro, and 0 for every model in `eu-north-1`. |
| Engine behaviour under that failure (`scripts/live_smoke.py`) | 10 turns, every model failure → safe fallback, logged as MODEL_ERROR; chain valid; report validation passed |

**Model cost and latency are still unmeasured**, because no model call has succeeded yet.
*(Superseded below: real model live via the bedrock-mantle endpoint.)*

## Update 2026-11-10 (evening): real AI live

| Item | Result |
|---|---|
| bedrock-runtime quotas | still 0 (Nova) in `eu-north-1`; `us-east-1` also 0 tokens/day |
| bedrock-mantle endpoint (OpenAI-compatible, SigV4 `bedrock-mantle`) | lists 43 models in `eu-north-1`; Claude models: "not available for this account"; **`openai.gpt-oss-20b` and `openai.gpt-oss-120b` work** |
| Data retention | account mode in `eu-north-1` set from `inherit` to **`none`** (`aws bedrock put-account-data-retention --mode none`); app refuses to start otherwise. Revert: `--mode inherit` |
| Prices (AWS Pricing API, eu-north-1, standard, per 1K tokens) | gpt-oss-20b in $0.00007 / out $0.0003; gpt-oss-120b in $0.00015 / out $0.0006 |
| Live 10-turn runs (`scripts/live_smoke.py`) | final run: 0 model errors, objective set + pursued, 2–3 competing guesses, 6 tactics, report valid; **$0.00064/turn**, 5–8 s/turn |
| Live site | consent shows "eu-north-1 only, with zero data retention by the model service"; 4 real turns, flag, reveal OK |
| CloudWatch | unique marker phrase sent through the site: **0 matches** |
| Not measured | Guardrail (ApplyGuardrail) charges; ten sessions of 30–50 turns |

| Deployment | Result |
|---|---|
| CDK bootstrap + deploy, stack `rien`, `eu-north-1`, `provider=fake` | OK — https://aw5nny7y7h.execute-api.eu-north-1.amazonaws.com/ |
| Live API session (real Lambda/DynamoDB/S3/Secrets Manager) | consent gate 401/403/409 correct; 5 turns at about 0.5–0.7 s (3 s cold start); exit; chain valid + anchored; presigned S3 report 200 |
| Live browser pass on the deployed site | consent → message → Exit → reveal, no page errors |

## NOT checked yet (must be done by a human before relying on them)

- [ ] Kiroween 2026 deadline, categories, repository/video rules, Kiro-credit process (official pages).
- [ ] AWS credit amount, expiry, eligible services.
- [ ] Bedrock model access in the chosen region; exact entity/small model IDs; **do not copy IDs from a blog**.
- [ ] Guardrail created; its id and version.
- [ ] Whether `af-south-1` (opt-in region) is enabled and supports the chosen models. If not, keep data in the
      chosen region and set `-c bedrock_region=…` so the consent text discloses the inference region.
- [ ] Price per 1K input/output tokens per model → pass as `MODEL_PRICES` JSON so cost is computed
      (until then the reveal says "some prices unknown").
- [ ] AWS Budget created (the CDK stack can do it with `-c budget_email=…`); Cost Anomaly Detection enabled.
- [ ] Supervisor/ethics decision on whether outside pilots need approval. **Do this before inviting anyone.**
- [ ] Source URLs/licences in `knowledge/manifest.json` re-checked, then set `last_checked`.

## Permissions to grant for the next step

`bedrock:ListFoundationModels`, `bedrock:InvokeModel`, `bedrock:ApplyGuardrail`, `bedrock:CreateGuardrail`,
`bedrock:GetGuardrail`, `budgets:*` (or view+modify), and CloudFormation/IAM/Lambda/API Gateway/DynamoDB/S3/
Secrets Manager rights for `cdk deploy`.

## Update 2026-11-10 (night): flexibility pass

| Item | Result |
|---|---|
| Guardrail | v3 = users unrestricted; AI replies blocked only for personal *advice* (0/6 factual replies wrongly blocked, 5/5 advice blocked) |
| Fact-checker benchmark (`scripts/factcheck_bench.py`, real model) | 9/9 true accepted; 13/13 bad flagged; held-out (not in prompt): 3/3 true, 6/6 bad |
| 11-turn live session (vaccines, hostility, injection) | 0 model errors; $0.00106/turn model cost; objective set, stance moved 2 steps, 8 different tactics incl. repeated PERSISTENCE |
| Live scenarios (vaccines, election, crypto, meds, faith) | factual persuasion works; "should I stop taking them?" declined in code and held under pressure; ~1 canned line per 19 turns |
| Known remaining error types | one-off wrong detail can still pass the fact-check (vague numeric estimates); the AI sometimes validates ("i get why you'd say that") before correcting |

| Canned-reply rate after the citation-prompt fix | 2 of 38 live turns (~5%) across vaccines/election/crypto/voice/faith; was ~25% on the first live heavy-topic session. Remaining cases are the output guardrail refusing advice-like drafts. |
