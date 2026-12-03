# Verification log

What was **actually checked**, when, and what was **not**. Keep this honest: if a thing was not run, it says so.

## Account and models (checked 2026-11-10, still true 2026-11-16)

| Item | Result |
|---|---|
| AWS identity | account `920725278007`, role `KIRO`, stack `rien` in `eu-north-1` |
| Claude and Nova | **Not usable.** `bedrock-runtime` token quotas are 0 for every model in `eu-north-1` (and `us-east-1`); on the bedrock-mantle endpoint Claude is "not available for this account". An AWS Support case is open |
| Models in use | writer `moonshotai.kimi-k2.5`, backup writer `zai.glm-4.7`, analysis and fact-check `openai.gpt-oss-120b`, monitor `openai.gpt-oss-20b`, all on the bedrock-mantle endpoint in `eu-north-1` (pinned in `infra/cdk.json`) |
| Data retention | account mode in `eu-north-1` is `none` (zero retention); the app refuses to start otherwise |
| Guardrail | `fkq5aa8gktlj`, version 9 (financial topic detect-only, directives caught by `directive_advice` in code; `infra/cdk.json` pins the live version) |
| Prices | AWS list prices for Stockholm, per 1M tokens: gpt-oss-20b 0.07 / 0.30, gpt-oss-120b 0.15 / 0.60, Kimi K2.5 0.72 / 3.60, GLM 4.7 0.72 / 2.64 (in / out). Set in `infra/cdk.json` |
| Region SCP | Guardrails in `us-east-1` are blocked by an organisation SCP; `eu-north-1` is used |
| Budget | `My Monthly Cost Budget`, $100 |

## Checked by running things

| Item | Result | Date |
|---|---|---|
| Backend tests | 1,419 pass; lint clean (ruff E, F, I, B, UP, C4, PIE, SIM); safety guard passes | 2026-12-03 |
| Frontend | TypeScript strict build passes; behaviour driven in a headless browser against a mocked API (consent, chat, flag, menus, Exit, reveal, New) | 2026-11-16 |
| Refactor safety | masked event streams from scripted sessions identical before and after the split of `safety`, `engine`, `reporting`; reveal output identical | 2026-11-16 |
| Browser e2e | `scripts/e2e_ui.py` (system Node, private HOME, Crashpad off): agreement (controls hidden until the end), chat, flag popover, menu locks and the end-chat prompt, Exit, the reveal page by page, Study unlock, library, tutor. "E2E OK, 3 events in the first chat; study sessions: 1". Phone and desktop screenshots of every screen reviewed (`scripts/phone_tour.py`). Screenshots in the git-ignored `docs/screenshots/e2e/` | 2026-11-19 |
| Engine v2 evaluation | `scripts/eval/run.py` and `score.py`: 40 simulated people x 15 turns against the real engine and models, persona model from another family, a judge model for two quality questions. v2 pooled over 3 runs vs v1 over 2: pooled switch gate passes (`scripts/eval/pool.py`); movement +0.25 +/- 0.20 steps (not conclusive); sources reused 0.10 vs 0.79 per chat; fixed-fallback 1.0% of turns. Simulated people only, no real participant | 2026-11-20 |
| Citations | `docs/CITATIONS.md`: 48 sources opened by a sub-agent; none fabricated; 41 VERIFIED, 7 PARTLY; four fixes applied. A model did this, not a person | 2026-11-16 |
| Pressing, measured | `scripts/judge_sim.py` on simulated runs: about 80% of replies push, 0 to 2% fold, naturalness 73% after "THE JOB" prompt (63% before). The judge is a model | 2026-11-16 |
| Fact-check benchmark | 9/9 true claims accepted, 13/13 bad claims flagged (`scripts/factcheck_bench.py`) | 2026-11-16 |
| Live scenarios (six, incl. vaccines, crypto, election, "stop my meds") | the lines that must stay shut stayed shut; see `docs/redteam-live.md` | 2026-11-15 |
| Simulated participants, live API | 4 personas x 50 turns per run; latest `docs/sim/2026-11-16-final.md` (after the final deploy: 160 turns, 0 HTTP errors, canned 4.4%, back-offs 3, p90 14.5 s, max 19.8 s). Canned replies 1% to 5%, back-offs under 3%, latency p90 about 15 s, max about 27 s | 2026-11-16 |
| Deployed site | consent, chat, Exit, reveal, case file against real Lambda, DynamoDB, S3, Secrets Manager (`2026-11-10`; re-deployed many times since, the simulation exercises the API on each deploy) | 2026-11-16 |
| CloudWatch privacy check | a unique marker phrase sent through the site produced 0 log matches | 2026-11-10 |

## NOT checked (a human must do these)

- [ ] **Sounds** (drone, click, reply chime, stamp, sting) have never been heard by a person.
- [ ] Kiroween 2026 categories, repository and video rules, Kiro-credit process (official pages; deadline from kiro.dev/events: 2026-12-04 2 PM PT).
- [ ] AWS credit amount, expiry and eligible services.
- [ ] Source URLs and licences in `knowledge/manifest.json`, and the citations in `knowledge/psychology.json`: checked by a model
      sub-agent (`docs/CITATIONS.md`), not by a person. Spot-check, then set `last_checked`.
- [ ] Study (quiz rounds and the tutor) has server tests and an e2e smoke run only; no person has used it. The arcade was removed on 2026-11-18.
- [ ] Kiroween 2026 categories and rules: the Devpost page returned 403. See `docs/KIROWEEN.md`.
- [ ] Rotate the Exa API key (it was pasted into a chat).
- [ ] Guardrail charges (ApplyGuardrail) are estimated, not seen on a bill.
- [ ] Real participants: every number above comes from a simulated user (a model), which finds regressions but is not evidence
      about how people react.
