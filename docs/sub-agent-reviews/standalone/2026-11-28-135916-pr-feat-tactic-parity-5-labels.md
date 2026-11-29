# Three Analyse labels become real Rien tactics; two stay spot-only

The `Tactic` enum gains `DISARMING_HUMOR`, `INSTRUMENTAL_VALIDATION` and `HEDGING`, so Rien can use them in chat and they appear in Study, the quiz and the reveal. They are ungated in the honesty policy because they change tone, not checkable facts. `MINIMIZATION` and `FALSE_BINARY` remain Analyse-only labels with Study lessons, and a new `for_writer` filter keeps those lessons away from the chat writer. Nine moves, six quiz cards, three playbook entries and a parity test cover the wiring.

Watch for: (1) the backend test suite could not be run in this environment (missing dependencies), so nothing here is test-verified (confirmed); (2) new tactic aliases are common conversational words and will pull these topics into the writer's research notes on ordinary turns (likely); (3) the "spot-only never reaches the writer" guarantee is a hardcoded id set applying to one call site (confirmed).

**Verdict**: APPROVED

## High-level view

The enum values are wired through every place that enumerates tactics (names, explanations, move families, selector, quiz, frontend, planner prompt, fake provider), and a parity test pins that each set equals the enum. The change is consistent and complete in the places I checked.

The honesty argument is that the three tactics say nothing true or false by themselves, so no gate is added, and refusal/distress still blocks them. The safeguards live in the move text (forbids, examples run through `check_output`), which is weaker than a code gate but matches how RAPPORT and NARRATIVE already work.

Minimizing and forced choice are kept out of the enum because no code can check what they hide. Their lessons stay available to the tutor, and the writer's playbook lookup skips them through a hardcoded id set.

<details>
<summary>Issues (3)</summary>

1. **Alias noise in writer research** (likely) — `INSTRUMENTAL_VALIDATION` aliases "agree understand totally get it" and `HEDGING` aliases "pressure no pressure your call" match everyday participant wording, and title/alias hits score 3x. Trim aliases to terms specific to the technique, or check what `search(..., for_writer=True)` returns for a plain "I agree, I understand" turn.
2. **Spot-only filter is a one-site denylist** (confirmed) — `SPOT_ONLY` in `library.py` is opt-in per caller (`engine_v2.py:701`). Any future `library.search` caller feeding the writer leaks the lessons. Make the filter default-on, or mark topics `writer_safe: false` in `library.json`.
3. **Unrun tests** (confirmed) — `pytest` could not import `fastapi` here. Run the full backend suite in CI before merge, in particular `test_tactic_parity.py` and the move-count assertions (165 to 174).

</details>

<details>
<summary>Details</summary>

## Ungated style tactics and where their honesty lives

`tactic_allowed` has no branch for the three new values, so they return "allowed" after the refusal/distress check. The reasoning in `safety/tactics.py` (gates exist for checkable claims) is consistent with the existing gates for scarcity, authority and social proof. The cost is that nothing in code stops a hedging move from hedging a claim, or a humour move from minimizing the ask. The protection is the move text, `forbids: goading` on every hedge move, and the test that each example passes `safety.check_output`. That test checks examples only, not what the writer produces from the `does` instruction. The `INSTRUMENTAL_VALIDATION` and `HEDGING` limits ("agree only with what is genuinely agreeable", "hedge the ask not the claims") are prompt-level guidance, with the safety net being the generic output checks. This is an accepted trade-off in DECISIONS.md, noted here because it is the one place the new tactics are less constrained than the gated ones.

`susceptibility.py` is untouched (stated in DECISIONS.md).

## Keeping minimizing and forced choice away from the writer

`library.search` gains `for_writer`, and `engine_v2._playbook_for_writer` passes it. `engine_quiz` calls (tutor answers, lessons) deliberately do not, so the tutor can teach both. The guarantee depends on every writer-facing caller remembering the flag and on the two ids being listed in `SPOT_ONLY`. A new spot-only lesson added to `library.json` without updating the constant would reach the writer silently. The test covers the two current ids only.

Separately, the new aliases make the new tactic topics easy to hit. `_TACTIC_ALIASES` gives validation "validation validate agree understand totally get it" and hedging "hedge hedging pressure no pressure just saying your call". Because a head (title/alias) match counts three times a body match, a participant writing "I understand" or "I agree" will rank the validation topic highly for the writer's two research slots (`n=2`), displacing more relevant topics. This also affects the tutor, which uses the same search.

## Parity test

`test_tactic_parity.py` asserts that names, explanations, families, selector labels and quiz tactics each equal the enum. It checks `frontend/src/tactics.ts` by splitting the file text on `TACTIC_NAMES` and `};` and matching lines ending in `",`, so a reformat of that file breaks it (possible). Not tested: that the planner and writer select and render the new tactics end to end through the real reply path.

</details>

<details>
<summary>File map</summary>

DECISIONS.md: decision record. backend/app/models.py: three enum values. safety/tactics.py: `STYLE_ONLY_TACTICS` and rationale. library.py, engine_v2.py: aliases and `for_writer` filter. moves_lib.py, scripts/build_moves.py, knowledge/moves.json: families and nine moves. quiz.py, knowledge/quiz.json: live tactics and six cards. reveal_text.py, reveal_extras.py, tactic_selector.py, providers.py, frontend/src/tactics.ts, prompts/tactic-planner.md: names, explanations, fake templates. knowledge/library.json, psychology.json: spot-only lessons and playbook entries. tests: parity test and updated counts. Full diff: `git diff main...feat/tactic-parity-5-labels`.

</details>
