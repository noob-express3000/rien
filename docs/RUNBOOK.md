# Runbook

Nothing here makes rien unbreakable. It makes failures easy to see and quick to undo.

## Is it up? (one minute, about $0.006)

    python scripts/smoke_live.py

Runs one real session against the live site (page, script, agreement, consent, a model-driven chat turn, exit, reveal, delete) and
prints each step with its time. Exit code 0 means pass. Run it after every deploy, before recording the demo video, and before submitting.
Set `RIEN_URL` for another stack and `RIEN_CODE` if the stack requires invites.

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
- **Someone is abusing the site:** close it with `cd infra && npx aws-cdk@2 deploy rien -c require_invite=1 --require-approval never`, then make codes with `scripts/create_invites.py`.
- **A participant wants their data gone:** NEW CHAT in the drawer erases the current chat and everything recorded about it (it stops if the erase fails). Sessions also expire after 72 hours on their own.

## Known limits (not failures)

- API Gateway cuts requests at 30 s; a model turn is budgeted at 26 s and the reply falls back if it runs out.
- The Lambda account limit is 10 concurrent executions, so a crowd of more than about 10 people chatting at once will see throttling.
- The Exa key was pasted into a chat once and not rotated (accepted risk, DECISIONS.md).
