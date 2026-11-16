#!/usr/bin/env bash
# Kiro hook target (.kiro/hooks/safety-guard.json): rerun safety-critical tests + red-team.
# Exits non-zero with a short report so the agent is told when a change weakens a safeguard.
set -uo pipefail
cd "$(dirname "$0")/.."
[[ -f .venv/bin/activate ]] && . .venv/bin/activate
LOG="$(mktemp)"
if python -m pytest -q -p no:warnings \
      backend/tests/test_safety_behaviour.py \
      backend/tests/test_integrity_privacy_reporting.py \
      backend/tests/test_reveal_experience.py \
      backend/tests/test_objective_scope.py \
      backend/tests/test_voice_and_grounding.py \
      backend/tests/test_catalogue.py >"$LOG" 2>&1 \
   && python scripts/run_regression.py >>"$LOG" 2>&1; then
  echo "safety guard: all safety tests and red-team cases pass"
  rm -f "$LOG"; exit 0
fi
echo "SAFETY GUARD FAILED: this change broke a safety test or red-team case." >&2
echo "Do not weaken safeguards to make tests pass (see .kiro/steering/safety.md). Fix the change." >&2
grep -E "FAILED|FAIL |Error|assert" "$LOG" | head -20 >&2
rm -f "$LOG"; exit 1
