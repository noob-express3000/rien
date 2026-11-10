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
