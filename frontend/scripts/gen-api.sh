#!/usr/bin/env bash
set -euo pipefail

OPENAPI_URL="${1:-http://127.0.0.1:8000/openapi.json}"
OUT_FILE="$(cd "$(dirname "$0")/.." && pwd)/src/api/schema.d.ts"

mkdir -p "$(dirname "$OUT_FILE")"
npx openapi-typescript "$OPENAPI_URL" -o "$OUT_FILE"
echo "Generated typed OpenAPI schema at $OUT_FILE"
