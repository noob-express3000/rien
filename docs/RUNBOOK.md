# Runbook

Nothing here makes rien unbreakable. It makes failures easy to see and quick to undo.

## Is it up? (one minute, about $0.006)

    python scripts/smoke_live.py

Runs one real session against the live site (page, script, agreement, consent, a model-driven chat turn, exit, reveal, delete) and
prints each step with its time. Exit code 0 means pass. Run it after every deploy, before recording the demo video, and before submitting.
Set `RIEN_URL` for another stack. The checks use their own tester code from `RIEN_CODE` or `.local/check_code` (never committed).

## Alarms

Four CloudWatch alarms watch the API (stack `rien`, region eu-north-1). They email the address in `budget_email` when it was set at deploy
time, and otherwise only show as ALARM in the CloudWatch console. To get email: `cd infra && npx aws-cdk@2 deploy rien -c budget_email=you@example.com`,
then confirm the subscription email AWS sends.

| Alarm | Meaning | First thing to do |
|---|---|---|
| LambdaErrors | 3 or more function errors in 5 minutes | CloudWatch Logs, group `rien-ApiLogs...`; run the smoke test |
| Api5xx | 5 or more 5xx responses in 5 minutes | same; check Bedrock service health in eu-north-1 |
| Throttled | requests refused for lack of concurrency (account limit is 10) | wait; a flood is the likely cause |
| SlowTurns | the slowest turns are within 3 s of the 30 s API limit | expected under load; replies fall back to the in-voice line |

## Recovering

- **Bad deploy:** `git checkout <last good commit>`, then `bash scripts/build-lambda.sh && (cd infra && npx aws-cdk@2 deploy rien --require-approval never)`. Data survives; the stack keeps its tables.
- **Stale page in a browser:** the page is served `no-cache`; a private tab always gets the current one.
- **Model unavailable:** the engine falls back to the backup writer model, then to an in-voice canned line (`safety.SAFE_FALLBACK_LINES`). The chat keeps working, with weaker replies.
- **Invite codes:** every code is printed once and only its hash is stored. Tester codes never expire and have daily quotas per code (UTC): 10 chats, 40 tutor answers, 40 quiz rounds, 30 analyses (`Settings.invite_quota`, override with the `INVITE_QUOTA` env var as JSON). The master code has none. With the stack outputs exported (`STORAGE=aws INVITE_PEPPER_SECRET_ARN=... SESSION_TABLE_NAME=... REPORT_BUCKET_NAME=... AWS_REGION=eu-north-1`): `python scripts/create_invites.py 5` makes five tester codes, `--kind master` a master code, `--revoke RIEN-XXXX-XXXX` switches one off at once (open sessions too).
- **Someone is abusing the site:** switch their code off with `--revoke`. Every route that starts model work, and the code check, has its own API limit (1 to 2 requests a second); the rest of the site shares 50 a second.
- **A participant wants their data gone:** the "+" next to Exit in the chat header (or the menu's Chat item, once the current chat has ended) starts a new chat, which erases the current one and everything recorded about it first (it stops if the erase fails). Sessions also expire after 72 hours on their own.

## Known limits (not failures)

- API Gateway cuts requests at 30 s; a model turn is budgeted at 22 s (the deployed stack's `TURN_BUDGET_SECONDS`;
  `Settings`' own code default is 26 s if that env var is ever unset) and the reply falls back if it runs out.
- The Lambda account limit is 10 concurrent executions, so a crowd of more than about 10 people chatting at once will see throttling.
- The Exa key was pasted into a chat once and not rotated (accepted risk, DECISIONS.md).

## Daily spending cap

`daily_cap_usd` in `infra/cdk.json` (default 3) is the estimated model spend per UTC day before new chats, Study and Analyse pause
("resting"). The `DailyCapReached` alarm emails `budget_email` when it is hit. To see today's spend: `aws dynamodb get-item
--table-name <SessionTable> --key '{"pk":{"S":"SPEND"},"sk":{"S":"YYYY-MM-DD"}}'` (micro-dollars). Change the cap and redeploy.
