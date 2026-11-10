#!/usr/bin/env bash
# Build the Lambda bundle into build/lambda (arm64, Python 3.12). No Docker required.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=build/lambda
rm -rf "$OUT" && mkdir -p "$OUT"

(cd frontend && npm ci --no-audit --no-fund && npm run build)

python3 -m pip install --quiet --upgrade --target "$OUT" \
  --platform manylinux2014_aarch64 --implementation cp --python-version 3.12 --only-binary=:all: \
  "fastapi>=0.115" "pydantic>=2.7" "mangum>=0.19" "pydantic-core"
# boto3/botocore are provided by the Lambda runtime.

cp -r backend/app "$OUT/app"
cp -r prompts knowledge "$OUT/"
mkdir -p "$OUT/frontend" && cp -r frontend/dist "$OUT/frontend/dist"
find "$OUT" -name "__pycache__" -type d -prune -exec rm -rf {} +
echo "bundle: $(du -sh "$OUT" | cut -f1) at $OUT"
