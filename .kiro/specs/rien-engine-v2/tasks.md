# Rien engine v2: tasks

Order matters: measure first, then build, then switch only on the numbers. Each task ends with the backend tests, ruff, the safety
guard and (for frontend tasks) the e2e green. UI layout work for the new reveal pages and the Study redesign come last (owner).

## Phase 0: verify and measure
- [x] 0.1 Verify per-direction PII actions for the Bedrock Guardrail in eu-north-1, and async self-invoke under the current IAM
      role. Record the answers in DECISIONS.md (design §6, §9)
- [x] 0.2 Persona bank: 40 personas with hidden stances, cares, cues, triggers, stubbornness, style (`scripts/eval/personas.json`)
      (R11.1)
- [x] 0.3 Harness: `run.py` in-process with real providers, persona model of another family, persona stance tracked by its own call;
      `score.py` with the deterministic measures and the judge (R11.2, R11.3)
- [x] 0.4 Baseline: run v1 over all personas, commit `docs/sim/eval-<date>-v1.*`, write the numbers into DECISIONS.md (R11.4)

## Phase 1: quick reliability fixes (independent of v2, ship first)
- [x] 1.1 Guardrail v8: mask PII in the person's messages, block it in replies; test with "67 mustang" (R10.1)
- [x] 1.2 Fast fallback that answers the last message; fixed lines never repeat in a chat (R10.2)
- [x] 1.3 Remove the false planner sentence; test that every tactic reason matches the recorded code path (R9.1)

## Phase 2: turns in the background
- [x] 2.1 Turn slot (conditional write), PENDING/DONE turn records, client turn id, `GET /v1/sessions/{id}/turns/{turn_id}` (R1.1, R1.4)
- [x] 2.2 Worker invocation (async self-invoke, retries 0, worker timeout 40 s, budget 20 s in code), Exit during a turn (R1.2, R1.5, R1.6)
- [x] 2.3 Browser: send, poll, show at max(think, hold); nudges through the same path; e2e updated (R1.3)
- [ ] 2.4 Load test with the simulator: no lost or doubled turns, concurrency within the account limit (R12.4)

## Phase 3: the case board and the referee
- [x] 3.1 `board.py` models, change-set application with caps, turn checks and the sensitive-attribute filter; `BOARD` events and
      folding; suspicion patterns in code (R2)
- [x] 3.2 `safety/referee.py`: rules R6.1 to R6.7 with unit tests and property tests (R6)
- [x] 3.3 Goal choice for room to move; win = movement from baseline held for two readings (R8)

## Phase 4: the move library
- [x] 4.1 Schema, precondition language and loader with in-memory indexes; tests for unknown fields and forbidden classes (R3.2, R3.4)
- [x] 4.2 Migrate press moves, engagement moves and playbook entries into the library (R3.5)
- [x] 4.3 Write the library: at least 150 moves across the 11 families, each with examples, evidence label and source; a citation
      check pass like `docs/CITATIONS.md` (R3.1, R3.3)

## Phase 5: thinking ahead and two drafts
- [x] 5.1 `prompts/read-plan.md` and the READ+PLAN provider method (mantle, bedrock, fake) returning analysis + board changes +
      candidates (design §3)
- [x] 5.2 `prompts/simulate-person.md` and SIMULATE ×3 in parallel; `planner.py` scoring with published weights; distress makes a
      candidate ineligible; `PLAN` events (R4)
- [x] 5.3 Writer gets the chosen candidate and board entries; two drafts in parallel, checks in parallel, pick rule; `DRAFTS`
      events (R5)
- [x] 5.4 `PREDICTION_CHECK` on the next message; within-chat estimates from prediction error (R4.5, R7.1)
- [x] 5.5 Harness run of v2; tune weights and knobs until R1.2 and R11.4 pass; record in DECISIONS.md

## Phase 6: learning across chats
- [x] 6.1 `Outcomes` table, rows written per turn (features only), deleted with the session (R7.2)
- [x] 6.2 Purge folds expiring rows into capped anonymous counts; `scripts/refresh_priors.py`; `knowledge/priors.json` (R7.2, R7.3)

## Phase 7: consent and switch
- [x] 7.1 Disclosure lines for simulating the person and cross-chat learning; consent version bump; EULA re-rendered (R12.1)
- [x] 7.2 Reveal content: what it considered, the case board per turn, how well it predicted you, moves per reply (R9.2 to R9.5)
- [x] 7.3 `ENGINE=v2` deployed; live smoke, live simulation, cost per turn measured (R12.3)

## Phase 8: UI (last)
- [ ] 8.1 Reveal page layouts for the new sections
- [ ] 8.2 Study redesign (see `docs/ROADMAP.md`, "Study, last")
- [ ] 8.3 Menu inside the screen (CRT on-screen display), if the owner still wants it

## Status (2026-11-20)
Done and live except: 2.4 (load test under concurrency) and all of phase 8 (UI). Deviations from the design, with reasons:
- 6.1: no `Outcomes` table. While a session exists its outcomes are its own events (so "delete my data" removes them with it); at the end
  of retention the purge folds them into one anonymous counts item (`LEARNING#COUNTS`) and deletes the session.
- 5.1: the observations and guesses are a separate call that runs beside READ+PLAN (faster, and the reply never waits for them).
- The move library has a `mode` (elicit or deliver) and the referee's delivery rule; both came from the evaluation runs.
- The switch gate is evaluated over pooled runs (`scripts/eval/pool.py`) because one run's movement number swings by about 0.25 steps.
