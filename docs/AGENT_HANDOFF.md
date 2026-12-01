# Agent handoff briefing

Read this first if you're a different agent (or a fresh session of the same agent) picking up work on `rien` cold.
It's written for an AI reading it, not a human — dense, mechanical, and focused on "what will break if you don't
know this," not narrative. For the human-facing story, read `docs/PROJECT_HISTORY.md`; for engineering judgment
examples, `docs/ENGINEERING_HIGHLIGHTS.md`; for the numbered decision log, `DECISIONS.md`.

## What this is, in one paragraph

A consented AI-persuasion demo. A participant agrees to chat with an AI that profiles them and tries to change
their mind, then sees a full "reveal" of how it did it. Two side modes need no consent: Study (lessons + a live
quiz + a tutor) and Analyse (paste any chat, see techniques flagged). Backend: FastAPI on Lambda, Python 3.12.
Frontend: TypeScript + Vite, no framework, hand-rolled DOM helpers (`el()` in `frontend/src/dom.ts`). Deployed on
AWS (`eu-north-1`) via CDK. The owner is a single person who reviews everything conversationally — there is no
separate PM or spec to consult; their instructions in chat ARE the spec.

## The one rule that governs every other decision

**The model may suggest; code decides.** Every model output is a typed object, every typed object passes a
deterministic Python safety check before it can affect anything a participant sees. If you're adding a feature
that lets a model's raw output reach the user or change state without a code-level check in between, you are
almost certainly doing it wrong — find the existing pattern in `backend/app/safety/` first.

## Non-negotiable workflow (the owner has stated this repeatedly; breaking it needs explicit permission each time)

1. **Branch → PR → merge → deploy → verify live.** Never commit straight to `main` (one narrow exception happened
   once this session: fixing a bug in a PR merged minutes earlier, same session, not yet reported as done — judge
   that exception narrowly, don't treat it as a precedent).
2. **Every change gets verified before being reported as done.** "The build passed" and "the tests pass" are
   necessary, not sufficient. If the change is user-visible, drive it live with Playwright and look at a
   screenshot or the actual DOM/network traffic. This project has caught real bugs (see §3 of
   `ENGINEERING_HIGHLIGHTS.md`) specifically because "looks right in the diff" was not trusted as the final word.
3. **Run both test suites and the linter before every PR:**
   ```
   source .venv/bin/activate && python -m pytest backend/tests -q --junitxml=junit_report.xml > /dev/null 2>&1; \
     head -c 150 junit_report.xml; echo; rm -f junit_report.xml   # reliable way to get an exact pass count here
   ruff check backend/app backend/tests
   cd frontend && npm run build && npm test -- --run
   ```
4. **Deploy is:** `bash scripts/build-lambda.sh` then `cd infra && source ../.venv/bin/activate && npx --yes
   aws-cdk@2 deploy rien --require-approval never`.
5. **If a change touches what the consent text promises, the text must still be true after the change — or it
   has to be corrected in the same PR.** This has been the source of real, caught bugs. `CONSENT_VERSION` in
   `backend/app/config.py` bumps every time the recorded disclosure text changes meaningfully; regenerate
   `docs/EULA.md` with `python scripts/render_eula.py` afterward, or `test_eula.py`'s repo-matches-served check
   will fail the build (correctly).
6. **If you remove a feature, remove it all the way through** — route, engine method, frontend API binding, and
   the tests that only exist to keep a now-unreachable endpoint "green." Dead, unreachable, cost-spending
   endpoints are a real pattern this project has produced before (the "For You" `/lesson` endpoint, removed
   2026-12-02) and are worth actively grep-ing for after any feature removal, not just trusting the obvious
   deletions.
7. **Don't delete an `EventType` enum member even after its write path is removed**, if sessions with real events
   of that type could still be inside their retention window (72h default, `backend/app/config.py`). `Event` is a
   strict Pydantic model; removing the enum member breaks deserializing any still-live event of that old type.
   Comment why it's kept, same pattern as `QUIZ_CARDS` in `backend/app/models.py`.

## Live-testing mechanics specific to this project (non-obvious, cost real time to learn)

- The deployed app needs a real invite code to get past the EULA screen. Create one:
  ```
  STORAGE=aws AWS_REGION=eu-north-1 SESSION_TABLE_NAME=rien-Sessions8896A56D-11PBJK5KSIVHH \
    EVENT_TABLE_NAME=rien-EventsD32975C2-N8SC916JNV3C REPORT_BUCKET_NAME=rien-reports65402a0a-dms2gwj5hvwl \
    KNOWLEDGE_BUCKET_NAME=rien-knowledgeb6f5c7b3-lws6echnyqin \
    INVITE_PEPPER_SECRET_ARN=arn:aws:secretsmanager:eu-north-1:920725278007:secret:InvitePepper086F5BF5-QZRt3QBmn0Ps-Bj1GLl \
    PROVIDER=fake python scripts/create_invites.py 1 --kind master
  ```
  **Revoke it when you're done** (`--revoke CODE`) — leaving live test codes outstanding is a real, if small,
  exposure on a public-facing demo.
- The live site is `https://aw5nny7y7h.execute-api.eu-north-1.amazonaws.com/`.
- A browser's `localStorage` carries `rien.eula`, `rien.code`, `rien.session`, `rien.study`, `rien.theme`,
  `rien.muted`, `rien.reduce-motion`. If a Playwright session behaves unexpectedly (an invite "switched off" that
  you just created, a quiz session that doesn't match the chat session, a stale consent version), clear
  `localStorage` and start the flow fresh before assuming it's a real bug — a majority of confusing test results
  this session turned out to be stale browser state from an earlier test in the same browser profile, not an
  actual regression. See `rien.study`'s own comment in `frontend/src/api.ts`: it's deliberately kept separate from
  the chat session, so a quiz score there will never reach a chat's Reveal page — that's by design, not a bug.
- The boot sequence (`frontend/src/boot.ts`) replays in full on every page load now (owner's explicit call,
  2026-11-25) — budget time for it when driving the UI with a tool, or click through "Begin"/"Skip" quickly.
- `browser_run_code_unsafe` (a Playwright power tool) has intermittently died mid-session in this sandbox,
  requiring a fresh `load_resource` call to recover — if it does, `browser_evaluate` is a distinct, more reliable
  tool for the same category of "run JS in the page" need; it did not exhibit the same drop in testing.
- The quiz's 10-second question timer is real and unforgiving when driving the UI with tool calls that each take
  several seconds of wall-clock overhead — if you need to click an answer chip, do it in the same tool call that
  detects the round is ready, not as a separate subsequent call, or the round will time out before your click
  lands.

## Where the money/safety caps live (read before writing anything that calls a model)

- `Settings.daily_cap_usd` / `spend.py` — a site-wide daily spend cap, checked via `engine.spend_ok()` before any
  model call that isn't already inside a session-level quota.
- Per-session quotas: `QUIZ_LIMIT`, `TUTOR_LIMIT` (both 40, `backend/app/engine_quiz.py`), `ANALYSE_LIMIT` /
  `ASK_LIMIT` (`backend/app/analyse.py`).
- `Engine._guard(step)` refuses to start a model call that can't finish before the turn's deadline
  (`min_call_seconds`, default 6s) — relevant if you're adding a new model call inside the turn pipeline, not the
  side modes.
- Any new unauthenticated or low-friction route that can trigger a real model call needs its own gating story
  (see `engine_quiz.py`'s retired `quiz_batch()` for the pattern that existed and was later judged too complex and
  removed — `store.claim_turn()` as an atomic generation lock, `spend_ok(None)` for no-session cases).

## Known, currently-open gaps (don't re-discover these from scratch)

- The audio-ducking fix for Study's lesson videos (pauses the ambient bed while a YouTube embed plays) is
  deployed but **not confirmed working in a real browser** — headless Chromium in this sandbox would not
  reliably start real playback to observe it. If you're asked to verify it, that's the first thing to actually
  nail down, ideally by asking the owner to check in their own browser rather than fighting the sandbox further.
- `frontend/src/api.ts`'s auth tokens live in `localStorage` with no expiry/sign-out mechanism beyond the 72h
  check added to `storage.ts` — a sub-agent review flagged this; check `storage.ts`'s current state before
  assuming it's still unaddressed, since this briefing may go stale faster than the code.
- Several earlier sub-agent review findings (regex over-matching risk in board psychometrics scoring, a one-turn
  lag in a susceptibility read, a stale corpus-size figure in `DECISIONS.md` #40) were re-surfaced in a
  2026-12-02 audit pass without being independently re-verified against current code. Don't treat them as either
  fixed or broken without checking — see `docs/sub-agent-reviews/task-board-psychometrics/`,
  `task-engagement-variety/`, `task-model-read-susceptibility/`.

## If you're being asked to continue after a context compaction or a new session

Check these in order, fast, before trusting anything else (including a prior summary, including this file if it's
old):
1. `git -C rien log --oneline -1` and compare against what any summary claims is the latest commit — summaries
   from a compacted context in this project have been caught describing a stale `main` state more than once.
2. `git -C rien status --short` — anything uncommitted or mid-branch needs resolving before starting new work.
3. The actual deployed state may lag `main` if a deploy was never run after the last merge — don't assume merged
   equals live; check `curl -s https://aw5nny7y7h.execute-api.eu-north-1.amazonaws.com/v1/eula | head -c 100` for
   the live `CONSENT_VERSION` and compare it to `backend/app/config.py`'s current value on `main`.
