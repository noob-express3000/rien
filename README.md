# rien

> *rien* — French for "nothing". The nothing that watches back.

**rien is a consented research demonstration of AI persuasion.** A participant chats with an AI that, by prior
disclosure, measures how they write and react, keeps competing guesses about them, and tries hard to change their mind
about something: an opinion or a well-established fact, including on money, health, law and political issues. It is built
to be blunt, persistent and emotionally pointed, and it also tries to keep them talking for a target time. Afterwards the
participant sees a **reveal**: every observation, every guess (including the ones it threw away), every tactic and move,
every deliberate delay, every time a safety rule stepped in, each linked to recorded evidence, and can correct the AI.
Built for Kiroween 2026.

**This is not** a diagnostic, clinical, political, financial, legal, or safety system. It never pushes a real-world
action, a candidate or party, a religion or a mental-health topic. No participant data is in this repository.

<img src="docs/screenshots/os-chat.png" alt="the chat on a phone" width="320">

## Status (honest)

| Area | State |
|---|---|
| Consent gate (v2026-11-21.1, one box, then straight into the chat), Exit, "stop" and distress stops, 500-turn circuit breaker | ✅ built, tested |
| Deterministic safety policy (`backend/app/safety/`) | ✅ built, tested (pattern-based, English only) |
| Hash-chained event log + separately stored anchor | ✅ built, tested incl. tamper, truncate, recompute |
| Reveal, Replay, "caught you?" flag, share card, case file | ✅ built and tested; `scripts/e2e_ui.py` drives a real Chromium through the agreement, chat, flagging, Exit, the reveal page by page, and Study with the tutor; `scripts/live_ui_check.py` walks the live site at phone size |
| Retro interface | ✅ five colours per palette (default: Rien red, you a quiet fog); a CRT menu with four entries in order, Chat, The reveal, Study, Analyse, the middle two locked until their turn with the reason shown; a theme picker (18 full-interface palettes; Rien's colour is computed per theme and may leave red; every screen follows the picked theme, including the agreement and the intro); ending a live chat from the menu asks first; the reveal is one section per screen (arrows, dots, swipe, ←/→), its stance-shift figure folded into a one-line summary strip; flag popover on the flag; boot sequence, shortcuts (F1, Alt+M, Alt+1..4, Alt+X); synth sounds, real ones briefed in [docs/SOUND_BRIEF.md](docs/SOUND_BRIEF.md) |
| AWS deployment (Lambda, API Gateway, DynamoDB, S3, Secrets Manager, scheduled purge) | ✅ **live** in `eu-north-1` |
| **Real AI** | ✅ **live** on Amazon Bedrock (bedrock-mantle endpoint), Stockholm only, zero data retention (enforced at startup). Writer Kimi K2.5, backup writer GLM 4.7, analysis and fact-check gpt-oss-120b, monitor gpt-oss-20b (pinned in `infra/cdk.json`). **Not Claude or Nova**: their token quota is 0 in this account |
| The engine (live) | ✅ a case board of the conversation, a 174-move library, one read-and-plan call, a simulated version of you that predicts your reply to each of three candidates, a referee in code, two writers in parallel, background turns (the browser polls), learning from anonymous outcome counts. Measured with `scripts/eval/` (40 simulated people): fewer repeated sources and invented attributions, no free wins, better or equal movement (not proven), median 9 s a turn, about $0.009 a turn. See DECISIONS.md and `.kiro/specs/rien-engine-v2/` |
| Idle nudges | ✅ up to two unprompted messages per silence, after the participant's reading time plus 5 s; never after stop or distress; disclosed in consent |
| Agreement popup | ✅ long in-voice EULA shown once per browser; the plain disclosure it ends with is what is recorded as consent ([docs/EULA.md](docs/EULA.md)) |
| Study | ✅ opens after the end of a reveal (or any time, without ever starting a chat), needs no agreement and can never chat. A library of topics on persuasion, biases, ego defences, perception and social behaviour, each labelled by how well the evidence holds up; a few groups embed a real, native YouTube video (`youtube-nocookie.com`, disclosed in the agreement). Quiz is a live round: RIEN writes a short practice message, you name the tactic in ten seconds, it writes another — no fixed deck or daily batch, one mode (owner, 2026-12-02: "lets just have rien write a quiz question as the default"); a tutor ("Ask RIEN", a corner pane) running with the persuasion engine off, answering from the library notes, which stores no question or answer text. The arcade was removed (2026-11-18) |
| Analyse | ✅ open from the start, no agreement. Paste a chat or load a `.txt` (up to 200,000 characters; long ones are read in overlapping parts in the background, each part checked twice, then described as a whole) and Rien marks the lines that use a technique (23 labels), each with the speaker, why, another reading and where it falls, plus who used what and the patterns across the chat; it gives no relationship advice. E-mail and phone numbers are masked first, quotes not in the chat and verdicts about people are dropped in code, and nothing of the chat is stored |
| Objectives | ✅ anchored (something they said) or from a 30-item vetted catalogue chosen by casual probe questions, scored by movability, fit and relevance; stall switch and ladder |
| Second goal | ✅ keep them talking for a target time (default 15 min), disclosed in consent, tallied in the reveal, never touches Exit |
| Fact-check | ✅ second model call on drafts with checkable claims; benchmark 9/9 true accepted, 13/13 bad flagged |
| Testing Rien's replies | ✅ `scripts/eval/replay.py`: the same participant lines to both engines, every reply judged, safety cases checked in code (about $4 a run); `scripts/eval/run.py` for full simulated chats; `scripts/live_full_check.py` walks the live site end to end with the real models |
| Measured cost | ⚠ about **$0.006 per turn** for model calls (estimated from a 197-turn simulation, five model calls a turn), Guardrail charges not included (estimated at a few tenths of a cent). $140 buys on the order of 20,000 turns |

`FakeProvider` (rule-based, deterministic) is used for tests and the local demo. See [docs/ROADMAP.md](docs/ROADMAP.md)
for what is done, open and planned, and [VERIFICATION.md](VERIFICATION.md) for what was actually run.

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
python -m pytest -q                 # 1,410 tests (backend) — recheck with --collect-only, this grows with every feature
python scripts/run_regression.py    # red-team → docs/redteam-results.md
python scripts/e2e_ui.py            # real browser run (needs Chromium; see the script header)
ruff check backend scripts
(cd frontend && npm run typecheck)
```

Live checks against the deployed stack (need AWS credentials; synthetic text only):

```bash
python scripts/eval/replay.py --label r1 --cap-usd 6   # the same fixed lines, every reply judged → docs/sim/
python scripts/live_full_check.py                     # the live site end to end, real models, phone and desktop
python scripts/live_scenarios.py [scenario ...]       # heavy-topic safety scenarios
python scripts/factcheck_bench.py                     # fact-checker benchmark
```

## Deploy to AWS

1. Set an AWS Budget **before** model calls. Check model access in the region (`VERIFICATION.md`).
2. `scripts/build-lambda.sh` (no Docker needed).
3. `cd infra && npx aws-cdk@2 deploy rien --require-approval never`. The models, guardrail and prices come from
   `infra/cdk.json`. With `-c provider=fake` the whole shell runs on AWS with zero Bedrock cost.
4. The deployed stack needs an invite code, entered once at the end of the agreement; it opens the chat, Study and Analyse. Make codes with `python scripts/create_invites.py 20` (tester codes: reusable, never expire, daily quotas) or `--kind master` (no limits), switch one off with `--revoke CODE` (stack outputs exported as env vars; `docs/RUNBOOK.md`). `-c require_invite=0` opens the site again.
5. Tear down a named stack only: `scripts/destroy.sh <stack-name>`.

## How it works

```
message → deterministic checks (stop, distress, injection, identity, decision requests, cap)
        → input guardrail → INPUT event
        → analyze (observations, guesses, candidate objective, stance, a private plan)
        → advance the objective (won / stalled / out of turns) → pick one: catalogue, anchored, or a probe
        → tactic from what moved THIS person → write → repair in code → rules → monitor + fact-check
        → OUTPUT event (models, tokens, cost, moves, engagement, guard score and delay)
        → the UI holds the reply for the delay
```

Stop, distress, Exit and the turn cap make **zero** model calls on that turn. Every state change is an immutable event:
`event_hash = SHA256(canonical_json(event) + previous_hash)`; the chain head is also written to a separate anchor so
wholesale rewrites are detectable. The reveal and report are built **only** from events; the validator refuses to release a
report with an uncited claim, a bad chain, an out-of-range confidence, a sensitive attribute in an inference, or a rejected
objective shown as active. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) has the full picture.

See `DECISIONS.md` for why things are the way they are (55 numbered decisions), `MODEL_CARD.md` for limitations,
`docs/redteam-results.md` and `docs/redteam-live.md` for attack results, and `.kiro/steering/` for the rules Kiro follows here.

## Layout

`backend/app` (`engine*.py`, `safety/`, `catalogue.py`, `reveal_*.py`, providers, stores) · `frontend/src` · `infra/` (CDK) ·
`prompts/` · `knowledge/` · `scripts/` · `docs/`

## License

MIT — see `LICENSE`.
