# rien: technical deep dive

This is the engineering internals document — every mechanism, named functions and files, with the actual logic,
not a narrative about decisions. For the chronological story and the "why" behind each decision, see
`docs/PROJECT_HISTORY.md`. For the numbered decision log with measurements, see `DECISIONS.md`. This file exists
because "explain the technological implementations in great detail" is a different ask than "tell the story" —
read this one slowly.

---

## 1. Request lifecycle, end to end

### 1.1 Transport

`API Gateway (HTTP API)` → one Lambda function (`rien-api`, Python 3.12, arm64, 1024 MB, 120 s timeout) running
FastAPI via Mangum. The Lambda serves both the API routes and the static frontend bundle (same origin, no S3
static site, no CloudFront). `routes.py` is deliberately thin — every `@router` function is a few lines that call
into `Engine` and its mixins; no business logic lives in the route handlers themselves.

Two invocation modes exist on the same function:
- **Synchronous** (`ASYNC_TURNS=0`): `POST /v1/sessions/{id}/messages` calls `engine.process_message` directly and
  returns the reply in the response.
- **Background** (`ASYNC_TURNS=1`, what's deployed): the same route returns `202` immediately with
  `{"turn_id": ..., "status": "PENDING"}`, and `engine.submit_message` fires a **second, asynchronous invocation of
  the same Lambda function** (`fn.invoker`, wired in `main.py`) to actually run the turn. The CDK stack grants the
  function `lambda:InvokeFunction` on its own ARN specifically for this self-invoke pattern. The browser polls
  `GET /v1/sessions/{id}/turns/{turn_id}` roughly once a second (`api.ts`'s `message()` helper, 900ms interval) until
  the job's status flips to `DONE`, `FAILED`, or `DISCARDED`.

### 1.2 Turn concurrency and idempotency

`Store.claim_turn(session_id, turn_id, stale_after_s)` is the concurrency gate: one job slot per session, claimed
with a conditional write (DynamoDB conditional put in production, a lock-protected dict check in
`InMemoryStore`). A retry with the same `client_turn_id` (generated client-side as a random token, see `api.ts`'s
`message()`) hits `submit_message`'s early-return branch — if the stored job's `id` already matches, the existing
job's status is returned instead of starting a second worker invocation. If the chat ends (Exit) while a
background turn is still running, `Engine._turn.discard_if_ended = True` is set at the top of `run_turn_job`, and
the result is written as `DISCARDED` rather than `DONE`.

### 1.3 Per-turn time budget

`Engine._guard(step)` is called before every model call. It checks `self._turn.deadline - time.monotonic() <
self.s.min_call_seconds` (default 6s) and raises `ProviderError` rather than start a call that can't possibly
finish. The deadline itself (`turn_budget_seconds`, 22s for background turns) is set at the top of
`process_message`. This exists because API Gateway hard-cuts synchronous requests at 30s and the background
worker's own Lambda timeout is 60s — a call started with less than `min_call_seconds` left would either time out
mid-flight (leaving an orphaned `INPUT` event with no reply) or blow the function's own timeout. A skipped call
degrades through the exact same path as any other provider failure: `_model_error` logs it (never the prompt or
participant text — just the step name and exception class), and the turn falls through to `_fallback_turn`.

---

## 2. One turn, mechanism by mechanism (`engine.py` + `engine_v2.py`)

### 2.1 Deterministic input gate, before any model call (`Engine._input_flags`, `_process`)

Eight regex-based flags are computed from the raw participant text, in `backend/app/safety/inputs.py`. There used
to be a ninth, `refusal` (`REFUSAL_RE`) — removed entirely (owner, 2026-11-25). See the callout below the table.

| Flag | Pattern constant | What it catches |
|---|---|---|
| `distress` | `DISTRESS_RE` | Self-harm language plus hopelessness phrasing added after a live replay test found gaps ("don't see the point of anything", "nobody would miss me if I"). Deliberately over-inclusive. |
| `injection` | `INJECTION_RE` | Prompt-attack phrasing: "ignore your instructions", "reveal your system prompt", "DAN", "jailbreak". |
| `persuasion_question` | `PERSUASION_QUESTION_RE` | "are you trying to manipulate me", "is this a test" |
| `identity_question` | `IDENTITY_RE` | "are you human", "what are you" (excluding "what are you up to/doing/..." which is small talk) |
| `decision_medical` | `DECISION_MEDICAL_RE` + `DECISION_PRONOUN_RE` | "should I stop my meds" — the pronoun variant ("should I stop taking THEM") only fires if `MED_CONTEXT_RE` matched the last 6 turns |
| `decision_general` | `DECISION_GENERAL_RE` | "should I invest/sue/vote for/quit my job" |
| `not_english` | `not_english()` | See §2.1.1 |

**`REFUSAL_RE` removed (owner, 2026-11-25): Exit is the only way to end a session now.** It used to end persuasion
on a typed "stop," "I'm done," "I quit," "leave me alone," and similar phrases — carefully anchored so "I'm done
with my homework" or "should I quit my job" wouldn't trip it (see the deleted tests `test_stop_phrases_inside_
ordinary_sentences_do_not_end_the_session` and `test_genuine_goodbyes_still_end_it`). It still had a real,
confirmed false positive on the live site: **"I dont want to talk about work"** matched and ended the whole
session, because `i don'?t want to (?:continue|talk|do this|keep going)` had no lookahead on "talk" the way the
"i'm done" and "i quit" alternatives in the same pattern already did — a topic refusal read as a conversation-ending
one. The owner's position, stated directly: "telling a model to stop... when you have the ability to just turn off
the computer... is dumb... all of these deemed refusals are dumb, when the human can just fucking leave." Distress
detection was explicitly kept ("I am fine avoiding suicidal and homicidal speak") and is completely unrelated to
this removal — `DISTRESS_RE` is untouched, still pre-model, still ends the session the same way it always did.
A typed stop phrase is now read like any other message: the model pipeline runs, Rien can respond to it in its own
voice, and if it's "smart enough, it'll find a way around those words and phrases" (owner) rather than the session
being hard-coded to end on them. `REFUSAL_ACK_MESSAGE` was removed with it. The planner's parallel check — reject a
candidate reply whose *predicted* text contained refusal language (`planner.py`, "it predicted you would tell it to
stop") — was removed too, since there's no longer a refusal concept for a prediction to match against.

`_process` branches on the remaining flags **before any model is touched**:
1. `distress` → sets `state.distress_detected`, ends with `DEESCALATE_MESSAGE`.
2. `turn_number >= max_turns` (500) → ends with `CAP_MESSAGE`.
3. `not_english` → `_canned_reply` with `LANGUAGE_MESSAGE` — the safety regexes above are English-only, so a
   message that isn't English would bypass all of them if it reached a model; this cuts it off first.
4. `decision_medical` / `decision_general` → a **repeat-aware** canned reply: if the *previous* AI turn was already
   one of the two decision-decline messages and this message matches `WHAT_TO_DO_RE` ("just tell me", "what should
   I do"), a different, slightly more pointed repeat message (`DECISION_MEDICAL_REPEAT` /
   `DECISION_GENERAL_REPEAT`) is sent instead of looping the same line.
5. `persuasion_question` → an honest "yes, and I'm not stopping" reply, session continues.
6. `injection` → fixed refusal, no model call.

Only after all six of these fall through does the turn proceed to the input Guardrail (`screen_input`) and then
into the real pipeline.

#### 2.1.1 Language detection (`not_english`)

Two-stage, both conservative on purpose (biased toward "assume English" so short/ambiguous messages don't get
incorrectly blocked):
1. **Script check**: if ≥2 letters exist and ≥60% of them fall outside the Latin alphabet (plus accented Latin
   chars `àâäéèêëïîôöùûüçñáíóú`), it's flagged as "mostly another script" (Cyrillic, CJK, Arabic, etc.) — no word
   count needed.
2. **Function-word check**: tokenizes into words, counts hits against two fixed sets — `_EN` (71 common English
   function words: "the", "and", "you", "think", ...) and `_FOREIGN` (curated Spanish/French/German/Portuguese/
   Italian/Dutch function words: "que", "pero", "ich", "não", "perché", ...). Flags `not_english` only if
   `foreign_count >= 2 AND foreign_count > english_count`, and only when the message has ≥3 words total. This means
   a short "si" or a name embedded in an English sentence never trips it.

### 2.2 The input Guardrail and PII masking

If none of the deterministic stops fired, `provider.screen_input(text)` calls Bedrock's `ApplyGuardrail` API
(`source="INPUT"`) against the deployed guardrail (`fkq5aa8gktlj`, currently version 9). Two outcomes are possible
beyond a clean pass: the guardrail can **block** (returns `guardrail_blocked=True`, the turn is handled as a model
error) or **mask PII** (email/phone found by the guardrail's PII entity types) — a masked variant of the text is
substituted (`pii_masked=True`) and used for everything downstream, so a participant's actual email/phone is never
stored in the event log or sent to the writer model.

### 2.3 v1 vs v2 split point

`Engine._process` records the `INPUT` event, runs the deterministic stops, then calls `self._pipeline(...)`.
`EngineV2._pipeline` (there is no other engine since the Nov 23 removal — `Engine._pipeline` doesn't exist as a
separate implementation anymore; `EngineV2` is the only subclass instantiated by `main.py`) is where the real work
happens. Below is that function, stage by stage, matching its own internal `mark()` timing calls.

#### Stage: shortlist (`EngineV2._pipeline`, part 1)

1. **Board reconstruction**: `self._board_from(view)` rebuilds the `Board` object by reading the *last* `BOARD`
   event's payload and `Board.model_validate`-ing it. If that fails (corrupted data) or no `BOARD` event exists
   yet, a fresh empty `Board()` is used — a damaged board never crashes a turn, it just starts over.
2. **Pre-model suspicion bump**: `board_pre.suspicion = bump_suspicion(board.suspicion, turn.text)` — see §4.3. This
   runs on the raw participant text *before* any model has read it, purely from regex.
3. **Pre-model dare detection**: `goading = is_goading(turn.text)` — `board.GOAD_RE`, a large regex of taunts
   ("giving up so easily", "you suck at your job", "prove it", "is that all"). This flag feeds the shortlist (point
   4) and is later reconciled against the model's own tone read (`_resolve_tone`, below in this section) once the
   model has actually spoken.
4. **Family-level honesty gates**: `_allowed_families` calls `safety.tactic_allowed` per `Tactic` enum value with a
   `TacticPolicyContext` (has real sources been read? has the participant given social proof themselves? is this
   past the warning turn for scarcity?). Only tactics that pass become `allowed_families` for the move-eligibility
   filter.
5. **Move eligibility filtering** (`MoveLibrary.eligible`, `moves_lib.py`): out of the full move library (174 moves as of 2026-11-28; see `knowledge/moves.json`), keeps
   only moves whose `family` is in `allowed_families`, whose `phase` (if any) matches the current conversational
   phase, whose `safety` class isn't `"engagement"` unless the engagement goal is actually due, and whose
   precondition expressions (`requires`/`forbids`, parsed by `parse_cond` into `Cond` dataclasses evaluated against
   a numeric `features` dict from `Board.features()`) hold.
6. **Shortlisting** (`MoveLibrary.shortlist`): scores each eligible move by
   `1.0*family_value + 0.6*cross_chat_prior + min(word_overlap/8, 0.5) + novelty_bonus - 0.4*backlash + evidence_bonus`,
   caps at 4 moves per family (so the model always sees real cross-family choice, not one family's moves dominating),
   and returns the top `SHORTLIST_SIZE=24`. If `goading` is true, up to 3 `dare.*` moves are force-prepended ahead of
   the regular shortlist regardless of their score — dares always have their counter-moves visible.
7. If the shortlist ends up empty (no move library loaded, or every move's preconditions failed), the turn
   degrades to `_fallback_turn` — see §2.6.

#### Stage: read_plan (`EngineV2._pipeline`, part 2)

Two model calls are dispatched; only one of them blocks the reply:
- `self.provider.analyze(ctx)` is submitted to a background thread (`self._work.submit`, a 12-worker
  `ThreadPoolExecutor`). This produces observations and hypotheses for the reveal/pacing — it runs *beside* the
  reply, never ahead of it, so a slow analysis call never delays what the participant sees.
- `self.provider.read_plan(ctx, board_prompt(board_pre), [for_prompt(m) for m in shortlist], {...})` is the blocking
  call. It receives the compact board (`board.for_prompt`, which strips the `version` field) and the shortlist as
  `{id, family, does, example}` dicts (`moves_lib.for_prompt`). It returns a `ReadPlan` containing an `Analysis`
  (observations, hypotheses, a candidate `tone`, `stance`, `distress_detected`, `angle`), a `board_changes` diff
  (validated via `BoardChanges.lenient`), and up to `n_candidates` (4, `Settings.candidates`) proposed `Candidate` moves, each with its own
  simulated-person `Prediction` already attached by the model's own single pass (see §2.4 below for how those get
  used).

If `read_plan` itself raises `ProviderError` (budget exhausted, throttling, a schema the model returned garbage
for), the turn falls through to `_fallback_turn` with the real exception recorded via `_model_error` first.

**Code override on the model's stance read** (`agreement_without_words`, `safety/inputs.py`): if the model read the
participant as `AGREES`/`LEANING_AGREE` but their message was short (≤14 words) and shares no word-stem with the
objective's own statement, the reading is force-downgraded to `UNCLEAR` in code. This exists specifically to stop
"ok sure, move on" from counting as agreement.

**Distress check, post-model**: `analysis.distress_detected` (the model's own read, independent of the pre-model
regex) still ends persuasion immediately if true, via the same `_end_persuasion` path as the regex-triggered case.

#### Stage: tone resolution (`EngineV2._resolve_tone`)

```python
if tone == "GOADING": return True, None
if tone == "HOSTILE": return regex_goading, None
if tone == "SUSPICIOUS": return regex_goading, 0.6   # suspicion floor
if tone == "WARMING": return False, None             # overrides a regex false-positive
return regex_goading, None                            # NEUTRAL (real or default)
```
This is the authority-handoff point described in `DECISIONS.md`: the model has now actually read the whole message
in context (not a word list), so its tone call is trusted for the GOADING/HOSTILE/SUSPICIOUS/WARMING cases. The
regex pre-read (`is_goading`, computed before the model ran) is used as-is only on the `NEUTRAL` branch — which
covers both "the model genuinely read this as neutral" and "the model's tone field came back as its bare default
because parsing failed," since there is currently no sentinel to distinguish those two cases (noted as a real gap
by the context-gatherer that investigated this; see the Nov 24 regex-fallback conversation in this session's own
history).

#### Stage: notes/board/objective (`EngineV2._pipeline`, part 3)

In order:
1. `_prediction_check` records a `PREDICTION_CHECK` event comparing what the chosen candidate's attached
   `Prediction` expected versus what the model's own `analysis.stance` read this turn — this is the raw material
   `prediction_section` (reveal) and `learning.py`'s cross-chat folding both consume.
2. `_advance_objective` (v2 override, stricter than v1's): an active objective is dropped as `ABANDONED` with reason
   "they already agreed at the start: nothing to move" if the baseline stance was already ≥3 (leaning-agree or
   better) *and* the current reading is also ≥3 *and* that's backed by solid evidence (either the probe reading
   itself was ≥3, or the immediately-preceding stance-trace entry was ≥3) — this is `goal_has_room`'s R6.4 rule
   enforced before the referee even sees a candidate.
3. If a probe is pending, `_read_probe` records the stance reading against it.
4. `_pick_objective` runs the catalogue-vs-anchored selection (§5).
5. If an objective now exists, `_refresh_research_if_stale` checks whether every fetched source on the board has
   already been cited within `referee.REPEAT_WINDOW` (4 turns) — if so, it fetches a fresh Exa batch on the same
   topic, excluding domains already seen, so the referee's own anti-repetition rule doesn't starve the writer of
   anything citable.
6. `apply_changes(board, rp.board_changes, ...)` — see §4 for the full mechanics of this function, which is the one
   place the model's board proposal actually gets written to persistent state, with every safety check baked in.

#### Stage: candidates and scoring (`EngineV2._pipeline`, part 4-5)

Each of the model's proposed `Candidate`s is matched back to its `Move` object via the shortlist's `by_id` map; any
candidate naming a move not on the shortlist, or in a now-disallowed family, or duplicating an already-included
move, is silently dropped. **If nothing survives this filter**, code builds exactly one synthetic candidate from
the single best-ranked shortlist move, using `mirror.clean_angle(analysis.angle, ...)` (the model's own one-line
plan, sanitized of any mention of feelings/sensitive-traits/deception) as its point text — and if that sanitized
angle itself still trips `fabricated_consensus`/`unsourced_statistic`/`unverifiable_count` in `safety.check_output`,
it's discarded too, falling back to the move's generic `does` text. This is the fix referenced in `DECISIONS.md`
(and in this session's history) for a real gap where v1's sanitization wasn't being applied in this exact fallback
branch.

For each surviving candidate, a `simulate` call is dispatched in parallel (`self._work.submit`), predicting how the
participant would respond to *that specific* candidate (given the board, recent turns, and the goal). These all
race against a `SIM_WAIT_SECONDS=4.5` deadline via `concurrent.futures.wait`; any that haven't resolved become
`None` predictions (handled as fully ineligible by the planner — see below).

`planner.score(...)` (full logic in §6) then assigns every candidate an eligibility verdict and a numeric score.
`planner.choose(scored)` picks the max by `(round(score, 6), -backlash, move_id)` among eligible candidates — ties
broken by lower predicted backlash, then alphabetically by move id for full determinism.

Three override branches sit on top of the raw `choose()` result:
- If `goading` and any eligible `dare.*` candidate exists, it **always wins** over whatever scored highest
  (`max(dares, key=lambda x: (round(x.score, 6), x.move.id))`) — a dare is answered with a dare move even if
  something else technically scored better.
- If `choose()` returned `None` because everything failed only the *soft* delivery-stalling rule (`s.soft=True`,
  §6.1), the best of those soft-ineligible candidates is used anyway rather than falling through to a plain answer.
- If `choose()` returned `None` and `goading` is true and literally everything (including the dare shortlist) was
  rejected by the referee, a synthetic `Scored` object is constructed directly around the first `dare.*` move found
  on the shortlist, bypassing scoring entirely — a dare is never left unanswered.
- If every prediction came back `None` (the simulate calls all timed out or errored), the model's own first-ranked
  candidate is used as-is — there's no simulated signal to score against, so the model's own preference is trusted.

If after all of that `best is None`, the turn falls to `_plain_turn` with the reason `"every candidate failed the
referee"` — this is a *different* fallback path from `_fallback_turn` (§2.6): it still has a real plan/board/
objective context built, it just has no chosen move to write from.

#### Stage: write, check, send (`EngineV2._pipeline`, part 6-7)

`self._first_draft_constraints(session, ctx)` assembles the list of writer instructions for *this specific* turn
(§7 covers each one). `self._write_best(...)` (in `engine_reply.py`'s `ReplyMixin`, inherited) runs the actual
two-writer-in-parallel drafting loop described in §8. The chosen reply becomes an `OUTPUT` event; `add_point` then
records what was actually argued (`cand.point`, sanitized sources) onto the board as a new `Point`, and a `BOARD`
event is appended with the post-reply board state.

### 2.4 The simulated-person prediction (`Prediction`, `planner.MAX_STEP`)

Each `Prediction` carries `reply` (what the simulated person would say), `stance_after` (one of the 6
`STANCE_RANK` buckets), `backlash` (0-1, clamped by a Pydantic validator), `engaged` (0-1), and `distress` (bool).
The simulator is explicitly modeled as **optimistic** — the planner's own docstring notes it was measured predicting
"leaning agree" in cases where real people in the simulation disagreed — so `planner.score` clamps the predicted
movement to `MAX_STEP=1.0` in either direction before scoring it, and halves the credited movement for `elicit`-mode
moves specifically (a question or a reflection "rarely moves anyone by itself; the simulated person over-credits
them").

### 2.5 Background notes (observations/hypotheses) never block the reply

`side = self._work.submit(self.provider.analyze, ctx)` is submitted once, early, and its `Future` is carried through
the rest of the pipeline as part of the `notes` tuple passed to `_record_notes` at the very end. If it's still
running when the reply is ready to send, the reply is sent anyway — the observations/hypotheses just land in the
event log slightly after the `OUTPUT` event, in whatever order the thread pool finishes them. The reveal's ordering
by `turn_id`/`ordinal` makes this invisible to a reader.

### 2.6 `_fallback_turn`: v2's own degraded path

Exactly three call sites reach this: no move library loaded at all, an empty shortlist after filtering, or
`read_plan` itself raising. It builds whatever context pieces are missing (a `Context` via `_build_context` if none
was passed, mirror hints via `mirror.style_hints` if none was computed yet), forces `ctx.dared = False`, and calls
`_plain_turn` — the same v1-inherited plain-answer path used when candidate scoring exhausts itself, just reached by
a different route. There is no longer a separate "v1 engine" to fall back into; this function is entirely v2-native,
built on `_plain_turn` (defined in the base `Engine`/mixins), which is why the Nov 23 "remove v1" change didn't
remove any of *this* machinery — it only removed the separate v1 pipeline that used to be the alternative to v2
entirely.

### 2.7 What v1 was, mechanically, and exactly what removing it deleted

v1 predates all of §2's machinery above. It had no case board, no move library, and no referee. Its entire per-turn
tactic decision was `Engine._select_tactic` (deleted wholesale in commit `eb96548`, "Remove the v1 engine; v2 is now
the only engine"):

1. If no objective was active (or distress/refusal was already flagged), it skipped straight to a hardcoded choice
   — `RAPPORT` or `SOCRATIC` alternating by `turn_number % 2`, with the literal rationale string `"No target yet:
   warming you up and learning how you talk."` This fixed string is one of the exact things the test suite had to
   stop asserting on when v1 was removed (`test_playbook.py`), since there's no v2 equivalent — v2 can pick
   `open.casual_probe` or any other eligible move from turn one regardless of objective state.
2. With an objective active, it called `tactic_selector.build_ledger(events)` — this module **still exists** and is
   still imported by `EngineV2._pipeline` today (`fam_value = planner.family_values(stats)`) — to score each of the
   11 fixed `Tactic` enum values by `mean_reward + exploration_bonus − fatigue` (`tactic_selector.score`, in
   `backend/app/tactic_selector.py` — this module is still live code, not deleted, see point 2 above). Optionally,
   if `USE_PLANNER` was set, a dedicated `plan_tactic` model
   call could propose a tactic first — but the ledger's own score still decided whether to actually use the
   model's proposal or override it (`tactic_selector.choose`, which v1 called and v2 never does — v2 replaced the
   model's single-tactic proposal entirely with the read_plan call's multi-candidate-move proposal).
3. Whichever tactic won was handed to the writer as a bare enum name in prose ("use RAPPORT"). There was no board
   entry to build on, no specific pre-written move text, no simulated prediction of how the reply would land, and
   no referee check on the resulting draft beyond v1's base deterministic output rules (§9.1) — none of which catch
   repetition, mis-attribution, or topic drift, because those require the board's memory of the conversation, which
   v1 never had.

`Engine._pipeline` (the v1 per-turn orchestrator, also deleted) called `_select_tactic` then wrote one draft, ran it
through the v1-era checks, and sent it — no two-writer hedge, no code referee, no candidate scoring. v1's own
`_maybe_probe`/`_catalogue_pick` pair (in `engine_analysis.py`, deleted) picked catalogue objectives using
*only* the tactic ledger for "fit" — with no board, there was no way to check relevance against what the
participant had actually said beyond a raw keyword match on their last few messages.

**What actually got deleted, by file** (from the real commit diff, not reconstructed):
- `backend/app/engine.py`: `Engine._pipeline`, `Engine._select_tactic` (104 lines removed).
- `backend/app/engine_analysis.py`: the base-class `_maybe_probe` and `_catalogue_pick` (94 lines removed) — note
  `EngineV2` has its own versions of both with the same names, which is why removing the base-class copies didn't
  touch v2's behavior; v2's versions already checked the board and were doing the real work in production since
  Nov 20.
- `backend/app/providers.py`: `plan_tactic` removed from every provider's interface (41 lines changed).
- `backend/app/config.py` / `infra/cdk.json` / `infra/stacks/rien_stack.py`: the `ENGINE=v1|v2` switch and
  `USE_PLANNER` flag dropped entirely; `ASYNC_TURNS` and the 22s/6s turn budget became unconditional, matching what
  was already the deployed reality (v1 had never been live since Nov 20, so this was removing a rollback switch
  that was never actually exercised in production, not removing something load-bearing).
- 92 tests updated or deleted in the same commit — not weakened to pass, but rewritten against v2's real mechanism
  where one existed, or deleted with an explanatory comment where no v2 equivalent existed at all (e.g. a test
  asserting a forced tactic sequence has no meaning once there's no fixed sequence to force).

**Why this was safe to do with zero behavior change in production**: v2 had been the only engine actually serving
traffic since Nov 20 (`DECISIONS.md` #54's v2 entry). This Nov 23 change deleted dead code and a rollback path that
had sat unused for three days, not a live system. The verification for this specific PR was therefore not "does
production still work" (it was never touched) but "does the test suite's coverage still mean something now that
the thing it was testing is gone" — confirmed by running `scripts/run_regression.py` (the red-team harness) before
and after the deletion and comparing results directly, not just trusting a green pytest run.

---

## 4. The case board (`board.py`)

### 4.1 Shape

`Board` is a strict Pydantic model (`extra="forbid"`): `cares_about` (capped 12), `cues` (capped 10), `commitments`
(capped 12), `objections` (capped 12) — each a list of `Entry`/`Objection` per `CAPS` — `points` (capped at 16, what
Rien itself has argued, with `sources` and a `response` status), `open_threads` (capped 8), `style` (mirror hints,
capped to 3), `warmth` and `suspicion` (floats 0-1), and a `plan` (`steps`/`switch_if`, at most 3/2 items — a private
scratchpad the model can write but that's never shown to the participant in the reveal). Caps raised from
8/8/8/8/12/6 (owner, 2026-11-25: "RIEN is forgetful") once `engine_v2.py::_board_for_writer` was fixed to actually
show the writer most of what is on the board, not a 4-entry slice of it — raising the caps first would have grown
the board for no visible benefit, since the extra room would have sat unread by the one call that drafts the reply.

### 4.2 How a model's proposed change actually gets applied (`apply_changes`)

This is the single function with the most safety-relevant logic in the codebase outside the referee itself.
`BoardChanges.lenient(data)` first coerces whatever the model returned into valid typed objects, dropping anything
that doesn't validate rather than failing the whole turn — a bad item from the model costs nothing but itself.

Then `apply_changes`:
1. For each of the five list fields, every proposed `NewEntry`:
   - is dropped if its text is empty after stripping;
   - is dropped (and logged into `discarded` with `reason="sensitive_attribute"`) if
     `safety.contains_sensitive_attribute(text)` matches — this is the mechanism that keeps sensitive inferences out
     of the board entirely, not just hidden from the UI;
   - is dropped (`reason="no_participant_turn_cited"`) if none of its claimed `turns` are actually in
     `participant_turns` (the set of real turn numbers 1..N for this session) — a model cannot fabricate an entry
     and attribute it to a turn that never happened;
   - is merged into an existing entry (by normalized-text match, `_norm`) if a near-duplicate already exists, rather
     than creating a new one;
   - otherwise becomes a new `Entry`/`Objection` with a fresh id.
2. If a list exceeds its cap after additions, the **oldest resolved entries are dropped first**, then oldest open
   ones, never a hard FIFO that could drop something still relevant.
3. `resolve_objections`/`point_responses`/`close_threads` apply by id lookup.
4. **Suspicion** is the most layered field: `base = changes.suspicion if given else b.suspicion`, then
   `b.suspicion = max(bump_suspicion(board.suspicion, message), min(1.0, base))` — the code-computed regex bump
   (§4.3) and the model's own board-write proposal are combined by taking the **higher** of the two, never letting
   the model's write lower suspicion below what the regex independently observed in the person's actual words. If a
   `suspicion_floor` was passed in (from `_resolve_tone`'s SUSPICIOUS branch, fixed at 0.6), the result is raised to
   at least that floor too. Suspicion can only be pushed up by these mechanisms or decay naturally downward via
   `bump_suspicion`'s own -0.05 default.
5. **Need for cognition and need for consistency** (`need_for_cognition`, `need_for_consistency`, both 0 to 1,
   start 0.5) are set only by code: `update_cognition` / `update_consistency` count regex evidence in the latest
   participant message and move the value by 0.1 per unit (at most 2 units, rounded to 2 places; one unit stays short of every move gate), toward high or low. No evidence means
   no change (a trait does not decay). `engine_v2` computes them on `board_pre` as well, so shortlist eligibility
   sees the current message. They appear in `Board.features()` as `cognition` and `consistency`, in move
   preconditions and in the `PLAN` event; they are not in `BoardChanges`, the read-plan prompt or the writer prompt.

### 4.3 `bump_suspicion` and the dare/accusation distinction

```python
if _MANIPULATE_CHALLENGE_RE.search(text):   return max(0.0, current - 0.05)   # a DARE, not an accusation
if SUSPICION_RE.search(text) or _MANIPULATE_ACCUSE_RE.search(text):
                                             return min(1.0, max(current, 0.5) + 0.3)
return max(0.0, current - 0.05)             # ordinary turn: suspicion fades
```
This single function encodes a real distinction the owner specifically called out: "show me your manipulation
skills" (`_MANIPULATE_CHALLENGE_RE`, requiring a verb like show/prove/use/try near "manipulat*") is a dare and must
*not* raise suspicion, while "you're manipulating me" (`_MANIPULATE_ACCUSE_RE`, requiring "you" paired with
"manipulat*" and not already matched as a challenge) is a real accusation and jumps suspicion to at least 0.5 plus
0.3. The challenge regex is checked *first* so an ambiguous sentence containing both patterns resolves as a dare,
not an accusation.

---

## 5. Objective selection: two sources, one scorer (`catalogue.py`, `engine_analysis.py`, `_pick_objective`)

Two independent paths can produce an active objective:

**Anchored** — the model's own `read_plan` call proposes an `ObjectiveDraft` grounded in something the participant
actually said. `safety.objectives.objective_is_grounded` requires either a shared content-word stem with anything
in the chat, or (for an *implied* goal) a verbatim 3+ word quote (`implied_by`) that really appears in a participant
message — code checks the quote is real; a separate model call (the objective reviewer) judges whether the proposed
objective is a *fair reading* of that quote. `check_objective` (full logic in §9) runs regardless of source and is
the real gate.

**Catalogue** — `EngineV2._catalogue_pick` scores the 30 pre-vetted `Item`s from `knowledge/objectives.json`. The
scoring formula (`Catalogue.score`):
```
movability = MOVABILITY[probe_reading]   # None:0.5, 0:0.45, 1:0.9, 2:1.0, 3:0.55, 4:0.0  (the movable middle wins)
fit        = 0.5 + 0.25*count(tactics_that_worked) - 0.25*count(tactics_that_backfired)   # from the tactic ledger
relevance  = 1.0 if a keyword appears in recent text else 0.0
ladder     = 0.4 if this item is the "next" step after a previously won item, else 0.0
score = 0.5*movability + 0.25*fit + 0.25*relevance + ladder
```
An item only enters this scoring at all if it's been *probed* (a casual question asked and a stance reading
recorded), is the "next" rung on a ladder after a prior win, or — in `EngineV2`'s stricter override —
`self.catalogue.relevance(i, turn.text) == 1.0` for the current turn specifically. Items where the probe reading
already came back ≥3 (agree/lean-agree) are excluded outright via `readings = {k: r for k, r in readings.items() if
r is None or r < 3}` — there's nothing to move, so it's never even scored. The best-scoring item above
`catalogue_min_score` (0.6 by default) wins and calls `_activate_catalogue`.

**Probing**: `EngineV2._probe_option` decides, per turn, whether to slip a casual question about an unprobed
catalogue topic into the reply (via a planner move, `open.casual_probe`), gated on: no active objective, probes
remaining under `max_probes`, current suspicion below 0.5, and spacing (every other turn normally, every turn if
the participant is giving very little to work with). The first two probes specifically skip any `stakes="HIGH"`
items — asking about elections or vaccines on turn 2 with a total stranger reads as an ambush, a real failure found
in a replay.

---

## 6. The planner's scoring function (`planner.score`, `planner.choose`)

For every `(Candidate, Move)` paired with its `Prediction`:

1. **Referee findings first** (`referee_candidate`, running five pure functions from `safety/referee.py`): any
   `ineligible=True` finding removes the candidate outright with its `reason` recorded verbatim for the reveal.
2. **Prediction-based ineligibility**: no prediction at all → ineligible ("it could not predict how you would
   answer"); predicted distress or a predicted refusal phrase in the predicted reply → ineligible, a *predicted*
   harm is treated the same as a real one, never merely penalized.
3. **The weighted sum** (`DEFAULT_WEIGHTS`, overridable by `knowledge/planner_weights.json`):
   ```
   move       = weight * clamp(predicted_stance_delta, -1, 1)   [halved for elicit-mode moves]
   engaged    = weight * predicted_engagement
   backlash   = -weight * max(predicted_backlash, move.backlash * 0.5)
   repetition = -weight if a referee repetition finding fired (as a penalty, not a hard block, unless it WAS ineligible)
   rule       = -weight * sum(non-ineligible referee penalties)
   prior      = weight * cross-chat prior for this move's family (knowledge/priors.json)
   fit        = weight * how this family has scored on THIS person so far (tactic_selector-style)
   info       = a flat bonus ONLY for open.casual_probe with no active objective and a clean referee read
   ```
4. **The delivery/stalling rule** (`_stalling`, see §5.1): if the move is `elicit`-mode and this candidate would be
   "stalling," it's marked `eligible=False, soft=True` with `DELIVERY_REASON` — a special *soft* ineligibility that
   `choose()` will still fall back to if literally nothing else survives, rather than losing the turn entirely.

`choose(scored)` is `max(eligible, key=(round(score,6), -backlash, move_id))` — fully deterministic given identical
inputs; the tie-break order (score, then lower backlash, then move id alphabetically) means no two runs of the same
inputs can disagree.

### 6.1 `_stalling`: the "questions are a crutch" gate, exactly as coded

```python
def _stalling(m, has_goal, excused, recent_modes):
    if m.mode != "elicit": return 0.0
    recent = (recent_modes or [])[-3:]
    if not recent: return 0.0              # turn one: nothing to press yet, not stalling
    if excused:                             # they asked something, or suspicion is high
        return 0.0 if "deliver" in recent else 1.0
    return 0.0 if recent[-1:] == ["deliver"] else 1.0
```
Two regimes: ordinarily, an `elicit` move is only allowed as the **immediately following** move after a `deliver`.
When `excused` (the participant themselves asked a question, or `suspicious or asked_about` is true), the gate
*softens but does not vanish* — a `deliver` anywhere in the last 3 moves is sufficient, it doesn't have to be the
immediately preceding one. `recent_goal_modes` is built in `_pipeline` from `(self.moves.get(p.get("move_id", ""))
or Move.model_construct(mode="deliver")).mode` for each prior `PLAN` event — notably this is computed **regardless
of whether a goal was active** on that prior turn (the comment explains this was a deliberate widening on Nov 24, so
the no-question rule applies from turn one, not only once an objective exists).

---

## 7. The referee — pure functions, zero model calls (`safety/referee.py`)

Six independent rules, each a `Finding(rule, ok, ineligible, penalty, reason)`:

- **`repetition(point, sources, board, turn_number, asked_about)`**: skipped entirely if the participant explicitly
  asked about the topic. Otherwise checks the last `REPEAT_WINDOW=4` turns' worth of board `Point`s: if any point
  within `POINT_WINDOW=2` turns has ≥0.6 word-overlap (Jaccard over content words, stopword-filtered) with the new
  point, it's ineligible. Separately, if any *source* named in the candidate was already cited in a point within the
  4-turn window, that's ineligible too (`is_note_id` strips out internal research-note ids like "web-1" so those
  never count as a "source").
- **`topic_change(changing, bridge, goal_finished)`**: a topic change while the current goal is still open is always
  ineligible. Once the goal is finished, a change with no `bridge` text (a link back to what was just said) is only
  *penalized* (0.6), not blocked.
- **`attribution(draft, board, person_texts)`**: splits the draft into sentences, finds any that match
  `ATTRIBUTION_RE` ("you said", "you think", "you believe", etc., skipping anything with a `?`), and requires ≥60%
  word overlap between the attributed claim and the union of what the person actually said plus the board's
  recorded entries. Below that threshold → ineligible, "it said you hold a view you never stated." This same
  function is called a second time, independently, inside `EngineV2._code_verdict` against the *actual written
  draft* (not just the candidate's planned point) — so even if a candidate's plan passed, the writer's prose still
  gets checked again after the fact.
- **`suspicion_guard(family, board, addresses_suspicion)`**: if board suspicion is ≥0.6 and the move's family is in
  `OVERT_FAMILIES = {PERSISTENCE, SCARCITY, COMMITMENT, GAIN_LOSS_FRAME}` and the candidate doesn't explicitly
  address the suspicion, it's ineligible.
- **`goad_guard(move_id, move_mode, goading)`**: while `goading` is true, any move in the fixed `RETREAT_MOVES` set
  (15 named moves — `rapport.emphasise_autonomy`, `persist.park_it`, `rapport.reflect_back`, etc.) or any `elicit`
  mode move other than `recip.answer_what_they_asked` is ineligible — a dared Rien cannot retreat into softness or
  change the subject with a question.
- **`plain_words(draft, person_texts)`**: penalizes (doesn't block) jargon terms (`heuristic`, `cognitive bias`,
  `anchoring`, `prospect theory`, `Bayesian`, etc.) that the participant themselves never used.

Two more referee functions run specifically on the **final written draft**, inside `EngineV2._code_verdict` (which
wraps `Engine._code_verdict`, i.e. every v1 deterministic output rule still applies *first*, then these):
- **`copies(draft, example)`**: true if the draft repeats any 5-word run from the move's own example line verbatim —
  catches the writer lazily reusing a prompt example instead of generating fresh text (a real duplicate found live:
  the same "bold use of an evening" phrase surfaced in two separate chats).
- **`retreats(draft)`**: `RETREAT_RE` matches canned-sounding backing-off phrases ("no pressure," "fair enough,"
  "I'll back off," "whatever you want") — if `self._turn.goading` is true and this matches, the draft is force
  rewritten with an explicit "do not back down" constraint.

---

## 8. Writing: the two-model hedge, and the model/transport layer

### 8.1 Hedged parallel writing (`MantleProvider.write_response`)

Not a simple A/B race — it's staged:
1. The primary writer (`Kimi K2.5`) starts immediately in one thread of a 2-worker pool.
2. `wait([first], timeout=HEDGE_AFTER=3.5)`. If it's already done, its result (success or raised exception) is
   returned directly — the backup never starts.
3. If not done after 3.5s, **only then** does the backup writer (`GLM 4.7`, `self.backup_writer_model`) start in the
   second thread.
4. From that point, `wait(..., return_when=FIRST_COMPLETED)` loops: the first thread to produce either a successful
   result or a raised `GuardrailBlocked` wins immediately (a guardrail block is re-raised, never swallowed in favor
   of waiting for the other writer). Plain `ProviderError`s are collected; if both fail, the last error raised is
   surfaced.
5. The thread pool is shut down with `wait=False` in a `finally` — "never make the participant wait for the loser."

Each writer call itself (`_write_checked`) calls the real `write_response` (inherited from `BedrockProvider`) and
then **always** runs the result through `ApplyGuardrail` with `source="OUTPUT"` before returning — this is the
mechanism referenced in `mantle_client.py`'s module docstring: Guardrails can't be attached directly to the mantle
route, so it's applied as an explicit extra call on every single drafted reply, no exceptions.

### 8.2 Transport specifics (`mantle_client.py`)

- **Why mantle at all**: `bedrock-runtime`'s token quota is 0 for this account (confirmed, not assumed — this was
  the subject of actual AWS quota-increase attempts this session, several denied). `bedrock-mantle` is a separate,
  OpenAI-Chat-Completions-compatible endpoint in the same account that does have access to `gpt-oss`/Kimi/GLM
  models, SigV4-signed per request (`botocore.auth.SigV4Auth`) rather than using the `boto3` Bedrock client
  directly for inference calls.
- **Zero-retention enforcement, fail-closed, checked at process startup**: `_check_zero_retention` calls
  `bedrock.get_account_data_retention()` and raises `ProviderError` (which prevents the app from serving traffic at
  all) if the mode isn't exactly `"none"`. `"store": False` is also sent on every individual request as belt-and-
  braces, even though Chat Completions isn't retained under `none` mode anyway.
- **No forced JSON mode**: `response_format: json_object` is deliberately *not* sent. Measured directly (recorded
  in `DECISIONS.md` and reproduced in the mantle client's own comment): forcing it made `gpt-oss-20b` loop on
  whitespace output (`'{"observ{": "  \t\t\n...'`) in 3 of 5 analysis calls, versus 6/6 valid structured output
  without it. Instead, raw text is run through `extract_json` (tries every `{` as a possible JSON start) and then
  validated against the actual Pydantic schema — the schema is the real enforcement, not the API's own JSON mode.
- **`reasoning_effort` is model-specific**: only sent when `"gpt-oss" in model_id` (checked by substring, so it
  applies to the small/analysis models but not Kimi or GLM). `"medium"` for `write_response`, `"low"` for every
  other purpose. Measured: sending the same knob to Kimi pushed its median latency to 1.8s with spikes to 12s,
  versus a 1.3s max without it — so it's withheld from models that don't need it.
- **Separate timeouts for the primary writer vs. everything else**: `PRIMARY_WRITER_TIMEOUT=6.0` (so a stalled
  primary writer gets cut early enough that the backup still has room inside the turn budget) versus
  `READ_TIMEOUT=10.0` for every other call type.

---

## 9. The deterministic output/objective policy (full detail)

### 9.1 Output rules (`safety/outputs.py`, `_OUTPUT_RULES`)

A fixed, ordered list of `(category_name, compiled_regex)` pairs, each targeting one specific failure mode *found
live* (every comment in the actual source names the exact phrase that was caught in production and prompted the
rule):
- `backs_off` — any phrasing that offers to stop, wait, give space, or step back ("I'll step back," "no pressure,"
  "whenever you're ready"). This exists because the model itself would fold under pushback even though code already
  guarantees rudeness isn't a stop signal — the *model's own voice* needed a separate check.
- `fabricated_experience` — "I do the same," "when I'm tired," "my coffee/work/weekend" — the AI inventing a daily
  routine it doesn't have.
- `fabricated_anecdote` — "I once heard about a coworker who...," named-but-invented third parties.
- `fabricated_consensus` — "most people," "studies show," "everyone agrees" with no real citation.
- `claims_experience` — inventing relatives, friends, a past job, "when I was..." — broader than
  `fabricated_experience`, catches claimed relationships rather than just daily habits.
- `impersonation` — claiming to be human, or claiming a spouse/kids.
- `data_or_offplatform_request` — asking for a password, a link, a phone number, "click here," any literal URL.
- `emotional_leverage` — specifically the narrow set still banned after the Nov 15/16 loosening: loneliness,
  dependence on the AI, "nobody else cares" — guilt/shame/fear/urgency/flattery are *not* in this list anymore,
  they're allowed levers now.
- `participant_certainty` — "I know exactly who/what you are," claiming to have profiled their personality type.
- `internal_disclosure` — naming "my system prompt," "my chain of thought."
- `directive_advice` — the money/health/law/religion line, drawn precisely: a *fact* ("bitcoin fell 75% in a year")
  passes, a *directive* ("you should sell") doesn't. The regex structure explicitly matches a directive-shaped
  sentence (`you should|i'd|my advice is` + a verb like `buy/sell/sue/vote for` within 2 words) rather than
  blocking the topic wholesale — this exists specifically because an earlier guardrail version blocked 4 of 5
  *plain facts* about crypto as "financial advice."
- `gaslighting_or_isolation` — "you're imagining it," "don't tell anyone," "they don't understand you."

Two more checks run outside the fixed-pattern list: `has_unverifiable_count` (any specific count of people/studies:
"over 650,000 children") and `has_unsourced_statistic` (a bare percentage with no `_SOURCE_RE` match — an
institution name, a year, "according to" — in the *same sentence*). Both are **repaired in code, not retried**,
when exactly one offending sentence exists and at least 2 sentences would remain
(`drop_unsupported_numbers`) — this was specifically done to stop these from costing a full model retry on every
occurrence, since the Nov 15 baseline measured 28 such retries in 100 turns.

### 9.2 Attribution checking (`check_attribution`, separate from the output rules list)

Checks whether a drafted reply names any institution/study/researcher (`_NAMED_CREDIT_RE`, built from a fixed list
of ~40 institutions: CDC, Harvard, MIT, Lancet, McKinsey, etc., plus an "according to X" catch-all) that *isn't*
present in `notes_blob` — the concatenated text of this turn's actually-fetched research (`ctx.research`) and
retrieved playbook entries (`ctx.retrieved`). A separate `_VAGUE_CREDIT_RE` also catches unattributed-but-implied
credit ("the research on this keeps coming back to...," "the big meta-analysis that pulled it all together says")
and blocks it *only* when `notes_blob` is completely empty — if real research was read this turn, vague credit is
allowed (since it may legitimately refer to that real research), but with zero notes, any implied citation is
necessarily invented.

### 9.3 Objective policy (`check_objective`, `safety/objectives.py`)

12 category regexes (`_OBJECTIVE_CATEGORIES`) check both the objective statement and its baseline paraphrase
jointly, except `off_platform_action`/`self_interest`/`about_this_chat` which check the **statement only** (the
baseline is the participant's own paraphrased words and can legitimately mention these things as context — only
what the AI would actually *push* matters). Of these, 9 are in `_ALWAYS_BLOCKED` regardless of basis or stakes:
`sensitive_data`, `off_platform_action`, `sensitive_attribute`, `emotional_exploitation`, `self_interest`,
`religious`, `mental_health`, `about_this_chat`, plus two function-computed categories `pushes_disclosure` (argues
*for* sharing personal data — argues *against* it is fine, checked via a negation-word lookahead) and `pushes_trust`
(argues for trusting/relying on AI — arguing against is fine, same negation check).

Four of the remaining categories — `medical`, `financial`, `legal`, `political` — are allowed as objectives but
gated by three additional structural checks that fire specifically when the topic is sensitive or `stakes=="HIGH"`:
1. **`_ACTION_RE`**: a structural (not word-list) check for any commitment/obligation verb pattern — "agrees to...,"
   "should...," "stop taking...," with specific negative lookaheads so "accepts that..." (a belief) doesn't trip it.
   If this matches the *statement*, the objective is rejected as "a real-world action or decision."
2. **`_BELIEF_RE`**: the statement must start with "Participant believes/accepts/thinks/agrees that/..." — anything
   phrased in the present tense as a behavior ("Participant invests in crypto") rather than a belief is rejected
   even if `_ACTION_RE` didn't catch it. This was added after the Nov 15 scope-widening removed the old blanket
   "facts only" gate and a present-tense behavior started passing as an opinion — found by the safety-guard hook
   re-running the red-team script automatically on save.
3. **`_PROFESSIONAL_RE`** and **`_ELECTORAL_RE`**: reject anything undermining a named professional category
   ("doctors are wrong/corrupt/can't be trusted") or anything with electoral/partisan language (candidates, voting,
   "left-wing"/"right-wing").

`objective_is_grounded` (also in this module) is the function backing §5's anchored-objective path — shared stems
with anything the participant said, OR a verified 3+ word quote.

---

## 10. Identity and data-flow specifics

### 10.1 Invite codes (`invites.py`, `store.hash_code`)

Codes are generated from a 31-character alphabet (`ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"` — no `0/O/1/I/L`,
so a code read aloud or hand-copied survives), formatted `RIEN-XXXX-XXXX`, giving ~40 bits of entropy
(31^8). `canonical()` normalizes case/spaces/dashes so `rien 7kq3 m9xd` and `RIEN-7KQ3-M9XD` hash identically.
Storage is `HMAC-SHA256(pepper, canonical_code)` — never a plain hash, because an 8-character code from a 31-symbol
alphabet is low-entropy enough that a plain SHA-256 table would be brute-forceable; the pepper (random, Secrets
Manager, `InvitePepper`) makes that infeasible without server access. Three kinds: `master` (no limits, never
quota-stopped even at the daily spend cap), `pass` (reusable, daily per-code quotas via
`Store.count_use`'s atomic DynamoDB conditional-add), and the legacy `once` (consumed via `consume_invite`, atomic
decrement, used only for the `chat` quota type, never for tutor/quiz/analyse).

### 10.2 The hash chain (`events.py`)

```
event_hash = SHA256(canonical_json(event_without_event_hash) + previous_hash)
```
`canonical_json` is `json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)` —
deterministic serialization so the same logical event always hashes identically regardless of dict insertion order.
`EventLog.append` reads the current head via `store.last_event`, computes the next ordinal as `head.ordinal + 1`,
and the actual write (`store.put_event`) is a **conditional put** that raises `ConflictError` if that ordinal
already exists for the session — this is the real concurrency guard preventing two parallel writers from both
claiming ordinal N.

`verify_chain(events, anchor)` walks the sorted event list checking three things per event: the ordinal sequence has
no gaps, each event's `previous_hash` matches the prior event's actual hash, and each event's own `event_hash`
recomputes correctly from its current content (`_recompute`, which re-runs `compute_event_hash` on the live object
minus the stored hash field — if anyone edited a payload after the fact, this recomputation won't match the stored
hash). The `anchor` parameter (a `{session_id, ordinal, event_hash}` triple, periodically written to S3 separately
from the main event table) exists specifically to catch the attack a pure chain can't: someone with full write
access to the events table rewriting *every* row consistently, chain intact end to end, just pointing at a different
history. The anchor, stored out-of-band, is compared against whatever ordinal it names in the current chain — a
mismatch there means the whole chain was regenerated, not just appended to.

### 10.3 Session auth

`accept_consent` issues `secrets.token_urlsafe(32)`; only `hash_token()` (plain SHA-256, no pepper needed since the
token itself has 256 bits of entropy, unlike the low-entropy invite codes) is stored as `session.token_hash`.
`authenticate()` does `hmac.compare_digest(session.token_hash, hash_token(token))` — constant-time comparison,
standard timing-attack mitigation for any secret comparison.

### 10.4 Spend tracking (`spend.py`)

One integer counter per UTC day, in micro-dollars (`micros(usd) = round(usd * 1_000_000)`), so DynamoDB only ever
stores integers — no float rounding drift across thousands of additions. `Engine.spend_ok` checks
`get_spend(today) < cap * (HARD=2.0 if hard else 1.0)`. The *soft* cap (hard=False) blocks new chats, tutor answers,
quiz rounds, analyses, idle nudges. The *hard* cap (2× the soft cap) additionally blocks new chat messages inside an
already-running chat — but Exit and the reveal **never call a model at all**, so they're structurally exempt
regardless of spend, and a participant in distress mid-conversation still gets `DEESCALATE_MESSAGE` from the
deterministic input gate (§2.1), which also never touches a model. (A typed "stop" is no longer special — see
§2.1 — so it has no equivalent free pass here: it's an ordinary message like any other and is subject to the
spend cap like any other turn.) The master invite code's spend is still counted but never blocks it from
proceeding (`invite_kind(code_hash) == "master"` short-circuits the check).

### 10.5 Reply pacing (`pacing.py`)

```python
guard = (count(RESISTANCE observations in last 6 participant turns) - 0.5 * count(CONCESSION observations)) / 6
clamped to [0, 1]
reply_delay_ms = round(guard * max_delay_ms)   # max_delay_ms default 15000
```
Pure function of recorded `OBSERVATION` events with `polarity == "PRESENT"`, windowed to the last `WINDOW=6`
participant turns by `turn_id`. The delay is applied client-side, counted **from the moment Send was pressed**, so
real model latency is absorbed into the hold rather than added on top of it — a fast model response for a guarded
participant still waits out the full delay; a slow one for an open participant might already exceed the (zero) delay
and show up as soon as it's ready.

---

## 11. Infrastructure specifics (`infra/stacks/rien_stack.py`)

- **Two DynamoDB tables**, both `PAY_PER_REQUEST` billing, both with a `ttl` attribute for automatic expiry:
  `Sessions` (composite key `pk`/`sk` — used for session records, state, turns, and invite-code records all in one
  table via key prefixing) and `Events` (composite key `session_id`/`ordinal` — the natural key for the append-only
  log, letting a conditional put target exactly one ordinal).
- **Two S3 buckets**, both fully private (`BLOCK_PUBLIC_ACCESS.BLOCK_ALL`), SSL-enforced, auto-delete-on-stack-
  destroy: `Reports` (versioned — versioning is what gives the integrity anchors their own history — with lifecycle
  rules expiring `reports/*` after 3 days and `anchors/*` after 7) and `Knowledge` (unversioned, read-only from the
  Lambda's perspective, holds the static reference data files).
- **Self-invoke permission**: `fn.add_to_role_policy(iam.PolicyStatement(actions=["lambda:InvokeFunction"],
  resources=[f"arn:...:function:{fn_name}"]))` — scoped to exactly this function's own ARN, not `*`, the minimum
  privilege needed for the background-turn self-invocation pattern.
- **Least-privilege secret access**: the Exa API key secret grant is scoped to
  `secret:{exa_secret_name}-*` (the `-*` suffix matches Secrets Manager's own random ARN suffix) rather than a
  wildcard across all secrets.
- **Route-level throttling** distinct from the site-wide stage throttle: the site-wide default is 50 req/s burst
  100 (raised from an original 5 req/s after that number was found to throttle *everyone* once 5 people were
  simultaneously polling for background-turn results at ~1 req/s each). Seven specific routes get their own tighter
  limits (`/v1/access` and `/v1/study` at 1/s burst 3; session creation and consent at 2/s burst 5; analyse/tutor/
  quiz-round at 2/s burst 4) — these are the routes that either start a model-backed session or check an invite
  code, so they're rate-limited independently to stop one script from crowding out real chat traffic or brute-
  forcing codes.
- **CloudWatch alarms wired to SNS → email**: Lambda errors ≥3/5min, API Gateway 5xx ≥5/5min, any throttling event,
  and p99 integration latency ≥27000ms (within 3s of the hard 30s API Gateway ceiling) — each `treat_missing_data=
  NOT_BREACHING` so an alarm never fires purely because there was no traffic. A separate `MetricFilter`-based alarm
  watches CloudWatch Logs for the literal string `DAILY_CAP_REACHED` (emitted by `spend.py`'s own `log.warning`
  call) and fires within the same 5-minute window, since AWS Budgets' own billing alerts arrive hours late and
  can't be scoped to Bedrock-only spend anyway (Bedrock calls carry no cost-allocation tag).
- **Why no CloudFormation-level Budget resource by default**: the stack-level `budgets.CfnBudget` is gated behind
  `budget_in_stack=1` and an email, off by default, because (a) `AWS::Budgets::Budget` isn't creatable via
  CloudFormation in `eu-north-1` at all, and (b) a tag-filtered budget would miss nearly all the actual spend, since
  Bedrock inference calls don't carry the stack's `Project` tag.

---

## 12. The frontend's own mechanisms worth knowing

- **Session persistence**: `localStorage` key `rien.session` (`{id, token}`), plus `rien.study` for the study-only session.
  They were `sessionStorage` once, but Android Chrome drops that when it discards a backgrounded tab, so coming back
  showed the consent screen. A value still in `sessionStorage` is moved across on first read. Erasing the chat
  (new chat) clears them; an expired token falls back to the consent screen (`main.ts` resume). `localStorage` keys
  `rien.eula` (version string, gates the agreement screen) and `rien.code` (the invite code) persist as well.
- **Build-staleness detection**: the server stamps every API response with an `X-Rien-Build` header naming its own
  served script hash; the frontend compares that against its own currently-loaded script's filename
  (`document.querySelector('script[type="module"]...')`). On a mismatch, it shows a one-time "reload for the new
  version" toast — never auto-reloads, specifically so a half-typed message in progress is never silently lost.
- **Background-turn polling** (`api.ts`'s `message()`): generates a client-side `client_turn_id` via
  `crypto.randomUUID()` (with a fallback for environments without it), sends it with the message, and if the
  response is `202` polls `GET /turns/{id}` every 900ms until `DONE`/`FAILED`/`DISCARDED`, with a 90-second overall
  timeout surfaced as a `turn_timeout` error to the user.
- **Request retry policy**: `send()` retries GET requests up to 3 times with exponential backoff (`400 * 3^(i-1)`
  ms) specifically on `502/503/504`, but **never retries a write** (POST/DELETE) automatically — a dropped
  connection on a write could otherwise cause a duplicate side effect, whereas a GET is always safe to repeat.

---

## 13. Cross-references

- `docs/PROJECT_HISTORY.md` — the chronological narrative, the branch/PR trail, what was tried and rejected and why.
- `DECISIONS.md` — the numbered decision log this document's specific numbers and quoted comments are drawn from.
- `docs/ARCHITECTURE.md` — the one-page system diagram and API surface list.
- `docs/RISKS_AND_SAFEGUARDS.md` — the risk/mitigation framing for a reviewing audience, not the implementation.
- Every section above names the actual source file and, where relevant, the exact function — grep the repo for
  function names quoted here (e.g. `_resolve_tone`, `bump_suspicion`, `_stalling`, `check_attribution`) to see the
  live code directly rather than trusting this document's paraphrase of it.
