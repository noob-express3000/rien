#!/usr/bin/env bash
# Replace the Exa API key in Secrets Manager. The key is read from stdin or a hidden prompt, never from an argument
# (arguments end up in shell history and process lists), and is never printed.
#
#   scripts/rotate_exa_key.sh                      # prompts, input hidden
#   pbpaste | scripts/rotate_exa_key.sh            # or pipe it in
#
# Afterwards: revoke the OLD key in the Exa dashboard (this script cannot), then run `python scripts/simulate.py --turns 5`
# and check that a topic-research source shows up in a reveal.
set -euo pipefail
SECRET="${EXA_SECRET_NAME:-RIEN_EXA}"
REGION="${AWS_REGION:-eu-north-1}"
if [[ -t 0 ]]; then read -r -s -p "New Exa key: " KEY; echo; else read -r KEY; fi
[[ ${#KEY} -ge 20 ]] || { echo "that does not look like an API key (too short); nothing changed" >&2; exit 1; }
aws secretsmanager put-secret-value --secret-id "$SECRET" --secret-string "$KEY" --region "$REGION" >/dev/null
echo "updated $SECRET in $REGION. Now revoke the old key in the Exa dashboard."
