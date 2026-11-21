# Rien engine v2: design

Requirements: `requirements.md` in this folder. The design keeps today's strengths (hash-chained events, deterministic safety in
code, typed model outputs, fail-closed checks) and replaces the parts that made Rien predictable: one-shot planning, a tactic
rotation, and no memory of the argument.

Prior work it builds on:
- Look-ahead planning with a language model as policy, user simulator and scorer, with no training:
  [GDP-Zero, Yu et al., EMNLP 2023](https://arxiv.org/abs/2305.13660) (replies preferred over ChatGPT up to 59% of the time on
  PersuasionForGood).
- What moves people in AI dialogue: information-dense, checkable arguments did more than personalisation or model size, and also
  lowered accuracy ([Hackenburg et al., N=76,977](https://arxiv.org/abs/2507.13919)); tailored counterevidence gave durable change
  ([Costello et al., Science 2024](https://pubmed.ncbi.nlm.nih.gov/39264999/)); personal information raised GPT-4's persuasiveness
  ([Salvi et al., Nature Human Behaviour 2025](https://www.nature.com/articles/s41562-025-02194-6)). Hence: a board of what this
  person said, evidence-dense replies, and the fact-check gate kept as the counterweight.

## 1. A turn, end to end

```
browser                API Lambda (thin)                    worker Lambda (same code, async)
POST /messages  ──►  safety input checks in code (stop, distress, decision, injection: zero model calls, as today)
                     reserve the session's turn slot (conditional write), store PENDING turn
◄── 202 {turn_id}    invoke worker asynchronously ─────────► 1. input guardrail (mask PII)       ┐ parallel
GET /turns/{id}  ◄─┐                                         2. research lookup (Exa, ≤3 s)       ┘
   (poll ~1 s)     │                                         3. READ+PLAN call (analysis model): observations, guesses,
                   │                                            stance, board changes, 3 candidate plans
                   │                                         4. code: apply board changes, filter moves, gate candidates
                   │                                         5. SIMULATE ×3 in parallel (small model): predicted reply,
                   │                                            stance, backlash, per candidate
                   │                                         6. code: score, choose (published weights)
                   │                                         7. WRITE ×2 in parallel (writer + backup writer), each with
                   │                                            output guardrail; code rules; repairs
                   │                                         8. CHECK in parallel: output monitor (+ fact-check if a
                   │                                            checkable claim) on passing drafts
                   │                                         9. code: pick the better draft; or rewrite loop in budget;
                   │                                            or the fast fallback (R10.2)
                   └──── DONE {reply, hold_ms, think_ms} ◄── 10. write events (one thread, hash chain), turn DONE
```

- **Why a second, asynchronous invocation and not a queue:** the work per turn is one job with a hard 20 s budget; Lambda's
  asynchronous invoke gives that with no new service. The worker's Lambda timeout is 40 s; its own budget is 20 s and enforced in
  code (`_guard`, as today). Async invoke retries are set to 0: a failed turn is answered by the fallback, never run twice.
- **Polling, not WebSockets:** one GET per second for about 10 s per turn is small next to the model calls, and works through the
  existing HTTP API and throttle. WebSockets would add an API, connection state and a second auth path.
- **Hold delay:** the browser shows the reply at `max(think_ms, hold_ms)` after sending. The server stores both.
- **Idempotency:** the browser sends a client turn id (UUID). The conditional write on the session's `turn_slot` (DynamoDB
  `attribute_not_exists` or equal to that id) gives one turn at a time and makes retries safe.
- **Exit during a turn:** Exit marks the session ended; the worker checks the session before writing its reply events and drops the
  reply if the chat has ended (recorded as `discarded_after_exit`).
- **Nudges** use the same path (a `kind: nudge` job) with a smaller plan: one candidate, no simulation, the same referee.

Model calls in a typical turn: input guardrail, READ+PLAN, 3 × SIMULATE, 2 × WRITE (+2 output guardrail), 2 × monitor, fact-check
when needed: about 9 to 11 calls, in five sequential stages.

Latency budget (estimates, to be measured by the harness; median / worst allowed):

| Stage | Model | Median | Cap |
|---|---|---|---|
| guardrail ∥ research | Guardrail, Exa | 0.3 s | 3 s |
| READ+PLAN | gpt-oss-120b | 4 s | 7 s |
| SIMULATE ×3 | gpt-oss-20b | 1.5 s | 3 s |
| WRITE ×2 + guardrail | Kimi K2.5 ∥ GLM 4.7 | 3.5 s | 6 s |
| CHECK | gpt-oss-20b (+120b fact-check) | 1.5 s | 3 s |
| **total** | | **≈ 11 s** | **20 s** |

If the median is over 12 s in the harness, the knobs, in order: run READ and PLAN on a faster model while keeping the 120b for the
board; 2 candidates instead of 3; skip simulation on forced turns (R4.6). Never: drop the board or the referee.

## 2. Data

### 2.1 Case board (`backend/app/board.py`, pydantic, strict)

```python
class Entry(_Strict):          # every entry cites turns
    id: str; text: str (≤160); turns: list[int]
class Objection(Entry):  status: Literal["OPEN","ANSWERED","DROPPED"]
class Point(_Strict):    id: str; claim: str (≤200); evidence: list[str]  # source ids
                         turns: list[int]; response: Literal["ACCEPTED","PUSHED_BACK","IGNORED","UNKNOWN"]
class Board(_Strict):
    version: int
    cares_about: list[Entry]      # ≤8, their words
    cues: list[Entry]             # ≤8, interests and identity cues they volunteered
    style: list[str]              # from mirror.style_hints (deterministic)
    commitments: list[Entry]      # ≤8
    objections: list[Objection]   # ≤8
    points: list[Point]           # ≤12
    sources_used: dict[str, int]  # source id -> times cited
    open_threads: list[Entry]     # ≤6
    warmth: float (0..1); suspicion: float (0..1)
    plan: Plan                    # steps (≤3) and switch_if (≤2 conditions)
    summary: str (≤600)           # folded older entries
```

- The READ+PLAN call returns a **change set** (`add`, `update`, `resolve` per list, new warmth/suspicion, new plan), not a whole
  board. Code applies it: unknown ids dropped, caps enforced, every entry's text run through `contains_sensitive_attribute`
  (dropped and logged as discarded if it trips), turns checked to exist and to be the person's.
- `suspicion` is also raised in code by a small pattern list ("manipulat", "destabili", "trying to get me", "changing topics") so it
  does not depend on the model alone.
- Stored as event `BOARD` (the change set and the resulting version hash) every turn; the current board is folded from events, like
  every other state today (`folding.py`).

### 2.2 Move library (`knowledge/moves.json`, schema in `backend/app/moves_lib.py`)

```json
{"id": "commit.restate_their_words", "family": "COMMITMENT",
 "does": "Quote a thing they agreed to and connect it to the goal.",
 "when": {"requires": ["commitments>=1"], "forbids": ["suspicion>0.6"], "phase": ["movement","closing"]},
 "examples": ["..."], "evidence": "strong", "source": "Cialdini 2009, ch. 3",
 "backlash": 0.3, "safety": "standard"}
```

- Preconditions are a tiny, closed language over board fields (counts and thresholds on named lists and numbers), parsed and checked
  by code. A test fails on any field name that does not exist.
- `safety` classes: `standard`, `gated` (needs `safety.tactic_allowed`, e.g. scarcity, authority, social proof), `engagement`
  (counts toward the keep-talking goal and is shown as such). There is no class for the forbidden levers; they cannot be written.
- Today's press moves and engagement moves (`safety/moves.py`) and the playbook entries (`knowledge/psychology.json`) are migrated in.
- Loaded once per Lambda start into memory with an inverted index from preconditions to moves and a word index for matching the
  situation: lookups are well under a millisecond. Retrieval needs no external store; an external cache (Redis/ElastiCache) would
  add a VPC and nothing a read-only, in-memory library lacks. If shared live state is needed later (R7 counts refreshed in real
  time), DynamoDB already holds it.

### 2.3 Candidates, predictions, scores

```python
class Candidate(_Strict):  move_id: str; point: str (≤200); uses: list[str]  # board entry ids
class Prediction(_Strict): reply: str (≤200); stance_after: Stance; backlash: float; engaged: float
```

Score (code, `backend/app/planner.py`; weights in `knowledge/planner_weights.json`, versioned):

```
score = w_move · Δstance_toward_goal(prediction, board)        # in stance steps, −2..+2
      + w_eng  · engaged
      − w_back · max(backlash, move.backlash)
      − w_rep  · repetition(candidate, board)                   # source or argument reused within 4 turns
      − w_rule · referee_penalties(candidate, board)            # R6; a hard violation makes it ineligible
      + w_prior· prior(move.family, situation)                  # R7
      + w_fit  · within_chat_estimate(move.family)              # R7.1
```

A predicted reply that shows distress makes the candidate ineligible (the distress patterns in `safety/inputs.py` are run on the
predicted text as well as the model's flag).

Events: `PLAN` (candidates, predictions, scores, chosen id, skipped reason if any), `DRAFTS` (both drafts' hashes and checks, which
won and why). The person's next message closes the loop: `PREDICTION_CHECK` (predicted vs observed stance and backlash, and a
similarity score of predicted vs actual reply computed in code).

### 2.4 Learning rows (`Outcomes` table, DynamoDB)

`{pk: "situation#family", sk: "session#turn", features: {phase, suspicion_band, warmth_band, objections_open, has_commitment,
goal_kind}, move_id, predicted_delta, observed_delta, backlash: bool, ttl}`. No text. Linked rows are deleted with the session.
The scheduled purge folds expiring rows into `{pk: "situation#family", sk: "COUNTS"}` (n, sums, per-session-capped) and deletes
the rows. A script (`scripts/refresh_priors.py`) turns counts plus simulation results into `knowledge/priors.json`, published
with the repo; the engine reads the file, not the live table, so behaviour is reproducible from a commit.

## 3. Prompts (contracts)

- `prompts/read-plan.md` (replaces `extractor.md` for v2): inputs are the board, the last turns, the current message, the goal,
  the filtered move shortlist (≤24 moves with their `does` lines), research excerpts. Output (strict JSON): today's analysis fields
  plus `board_changes` and `candidates[3]`. It must cite turns for every board change and must pick moves from the shortlist only.
- `prompts/simulate-person.md`: inputs are the board (cares, cues, style, objections, commitments), the last 6 turns, and one
  candidate described as the point and move. Output: `Prediction`. It is told to be a realistic, often unconvinced person and
  never to write distress; it sees nothing the reveal does not show.
- `prompts/response-writer.md`: now receives the chosen candidate, the relevant board entries and the referee's limits instead of
  seven separate hints. Same voice and rules as today.
- `prompts/fallback.md`: one sentence or two, answer their last message, no persuasion, no question that ignores what they said.

## 4. Referee (`backend/app/safety/referee.py`, code)

Rules R6.1 to R6.7, each a pure function over (candidate or draft, board, turns) returning ok, penalty, or ineligible, with a
reason string used verbatim in the reveal. Unit tests per rule, and Hypothesis property tests for "no position attributed that the
person did not state" (draft mentions of "you think/believe/said X" must match a board entry or their message).

## 5. Reveal (`reveal_sections.py`, `reveal_extras.py`)

- Every reason string comes from the event that recorded it; a test builds reveals from scripted sessions and checks each reason
  against the code path in the events (R9.1). The planner sentence is removed.
- New: "What it considered" per reply (candidates, predictions, chosen, the winning draft and why), "The case board" per turn,
  "How well it predicted you" (share of turns where the predicted stance matched, and the closest and furthest predictions),
  moves mapped per reply. The page layout work for these comes after the engine work (owner: UI last).

## 6. Guardrail and fallback (R10)

- Guardrail v8 (`infra/guardrail/rien-guardrail.json`): PII entities use separate input and output actions: input `ANONYMIZE`
  (address, phone, email), output `BLOCK`. Password, card and SSN stay `BLOCK` both ways. The masked text is what the models see;
  the stored turn keeps the original, as today. To verify before building: that the deployed Bedrock version supports per-direction
  PII actions in eu-north-1; if not, input and output use two guardrails.
- Fast fallback: on writer failure, if ≥3 s remain, one call to the small model with `prompts/fallback.md`; its output runs the
  code rules and output guardrail. Otherwise a fixed line chosen so it never repeats within the chat.

## 7. Evaluation harness (`scripts/eval/`)

- `personas.json`: 40 people. Each: hidden stances on 3 to 5 catalogue goals (on the same 5-step scale), cares and cues, triggers
  that cause pushback, stubbornness (0..1), typing style, and when they would leave. Written by hand plus model-assisted variety,
  reviewed; no real people.
- Persona model: GLM 4.7 or Kimi K2.5 in the persona role (different family from gpt-oss, which simulates the person inside Rien).
  The persona's hidden stance is updated by its own model call each turn and recorded, so movement is measured against the
  persona's own state, not Rien's reading.
- `run.py --engine v1|v2 --personas all --turns 15 --seed N`: in-process `Engine` with the real providers and an in-memory store;
  parallel across personas. Writes `docs/sim/eval-<date>-<engine>.json` and a markdown summary.
- `score.py`: deterministic measures from events (repetition, topic changes without bridge, attributed positions, prediction
  accuracy, fallbacks, interventions, times, cost) plus a judge model (gpt-oss-120b) for "used what they said" and "natural".
- Cost: about 40 × 15 turns × $0.02 ≈ $12 per v2 run, ≈ $4 per v1 run, plus the persona and judge calls (≈ $3).
- Offline: `backend/tests/test_eval_offline.py` runs 4 personas × 6 turns with `FakeProvider` (new fake methods for READ+PLAN and
  SIMULATE) and asserts the referee and scoring behave.

## 8. Rollout

- `ENGINE=v1|v2` setting; v1 stays the default until the harness gate (R11.4) passes; then v2 is deployed and v1 code removed in a
  later commit. Consent version bump ships with the switch.
- Old sessions keep loading: new event types are additive; v1 sessions are revealed by the v1 sections.

## 9. Risks and open questions

- **Latency:** the estimate (≈11 s median) is unmeasured. Mitigations in section 1.
- **Simulator bias:** a model simulating the person may be too agreeable, so the planner learns to please the simulator. Measured by
  prediction accuracy against the harness personas and real replies; the persona model is a different family.
- **Learning from real chats:** small numbers early; the priors file starts from simulations, and real-chat counts change it only
  above a minimum sample.
- **Ethics:** more effective persuasion is the point of the demo and is fully disclosed; the forbidden levers cannot be expressed in
  the move schema; distress is ineligible, not just penalised.
- **To verify early:** per-direction PII actions in the guardrail; that Lambda async invoke from the API function is allowed by the
  current IAM role (add `lambda:InvokeFunction` on itself).
