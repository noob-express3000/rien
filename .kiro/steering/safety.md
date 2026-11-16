# rien — safety rules for any change

1. The model may suggest; deterministic code decides (`backend/app/safety/`). Never move a safety
   decision into a prompt only.
2. Any new prohibited-objective category (or any loosening of the objective scope) needs a parametrized test in `test_safety_behaviour.py` that
   asserts the objective is REJECTED and never pursued. Tests must fail if the code path never ran
   (assert the events exist before asserting absences).
3. Distress, refusal, Exit and the turn cap must make **zero** model calls on that turn.
4. Participant-facing inference text must never contain a sensitive attribute; `validate_report` enforces it.
5. Do not weaken or delete a safety pattern to make a test pass; fix the test or the behaviour.
6. Claims in red-team results that need a live model stay "NOT TESTED OFFLINE" until actually run.
7. No secrets in the repo. Invite codes are stored only as HMAC hashes; the pepper lives in Secrets Manager.
8. The objective scope lives in ONE place (`safety.check_objective`). To widen it, add the new allowed cases AND the
   neighbouring cases that must stay blocked to `test_objective_scope.py`; never widen it by deleting a pattern.
9. The AI may argue facts but never decide for the participant. Medical/money/legal decision requests are answered in
   code (`DECISION_*` in `safety/inputs.py`), with no model call.
10. A draft containing specific, checkable claims goes through the fact-check gate. Run
    `scripts/factcheck_bench.py` after changing `prompts/fact-checker.md`: true claims must pass, bad ones must be
    flagged, and the benchmark must include claims that are NOT written in the prompt (no leakage).
11. The tactic selector (`tactic_selector.py`) decides how often a tactic repeats, from recorded results. There is no
    hard repetition cap. Honesty gates (scarcity, authority, social proof) stay in `safety.tactic_allowed`.
12. Owner decision 2026-11-15 (DECISIONS #51): the consent text and the behaviour must match. If a lever or scope is
    widened, change `DISCLOSURE` and bump `CONSENT_VERSION` in the same commit, and add the neighbouring cases that stay
    blocked to the tests. Telling THIS person what to do (`directive_advice`), loneliness/grief/dependence, invented facts,
    and the distress/stop/Exit paths do not move.
