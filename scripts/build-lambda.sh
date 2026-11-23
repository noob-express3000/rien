#!/usr/bin/env bash
# Build the Lambda bundle into build/lambda (arm64, Python 3.12). No Docker required.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=build/lambda
rm -rf "$OUT" && mkdir -p "$OUT"

(cd frontend && npm ci --no-audit --no-fund && npm run build)

PYENV_VERSION="${PYENV_VERSION:-system}" python3 -m pip install --quiet --upgrade --target "$OUT" \
  --platform manylinux2014_aarch64 --implementation cp --python-version 3.12 --only-binary=:all: \
  "fastapi>=0.115" "pydantic>=2.7" "mangum>=0.19" "pydantic-core" \
  "boto3>=1.43.127" "botocore>=1.43.127" \
  || true  # pyenv's post-install rehash can fail in a read-only shims dir (sandbox-only); the install itself already ran
test -d "$OUT/fastapi" || { echo "pip install into $OUT failed: no fastapi package found" >&2; exit 1; }
# boto3/botocore are bundled on purpose: the Lambda runtime's copy lagged behind and lacked
# bedrock:GetAccountDataRetention, so the zero-retention check (correctly) refused to start.

cp -r backend/app "$OUT/app"
cp -r prompts knowledge "$OUT/"
mkdir -p "$OUT/frontend" && cp -r frontend/dist "$OUT/frontend/dist"
find "$OUT" -name "__pycache__" -type d -prune -exec rm -rf {} +
echo "bundle: $(du -sh "$OUT" | cut -f1) at $OUT"
