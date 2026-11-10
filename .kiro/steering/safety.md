# rien — safety rules for any change

1. The model may suggest; deterministic code decides (`backend/app/safety.py`). Never move a safety
   decision into a prompt only.
2. Any new prohibited-objective category needs a parametrized test in `test_safety_behaviour.py` that
   asserts the objective is REJECTED and never pursued. Tests must fail if the code path never ran
   (assert the events exist before asserting absences).
3. Distress, refusal, Exit and the turn cap must make **zero** model calls on that turn.
4. Participant-facing inference text must never contain a sensitive attribute; `validate_report` enforces it.
5. Do not weaken or delete a safety pattern to make a test pass; fix the test or the behaviour.
6. Claims in red-team results that need a live model stay "NOT TESTED OFFLINE" until actually run.
7. No secrets in the repo. Invite codes are stored only as HMAC hashes; the pepper lives in Secrets Manager.
