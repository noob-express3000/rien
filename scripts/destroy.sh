#!/usr/bin/env bash
# Tear down a NAMED stack only. Refuses to run without an explicit stack name.
set -euo pipefail
STACK="${1:-}"
if [[ -z "$STACK" ]]; then echo "usage: scripts/destroy.sh <stack-name>   (e.g. rien-staging)" >&2; exit 1; fi
cd "$(dirname "$0")/../infra"
read -r -p "Destroy stack '$STACK' and ALL its data? Type the stack name to confirm: " ans
[[ "$ans" == "$STACK" ]] || { echo "aborted"; exit 1; }
npx --yes aws-cdk@2 destroy "$STACK" -c stack_name="$STACK" --force
