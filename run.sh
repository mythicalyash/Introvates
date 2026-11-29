#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
DATA_DIR="${INNOVEDAM_DATA_DIR:-$ROOT_DIR/data}"
BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"

ensure_data_files() {
  if ! find "$DATA_DIR" -maxdepth 1 -type f -name '*.xlsx' ! -name '~$*' | grep -q .; then
    echo "ERROR: No .xlsx domain workbooks found in '$DATA_DIR'." >&2
    echo "Place the PS-03 .xlsx files inside '$ROOT_DIR/data/' or set INNOVEDAM_DATA_DIR." >&2
    exit 1
  fi
}

ensure_deps() {
  echo "[1/3] Ensuring backend & frontend dependencies..."
  (cd "$ROOT_DIR/backend" && uv sync --dev)
  if [ ! -d "$ROOT_DIR/frontend/node_modules" ]; then
    (cd "$ROOT_DIR/frontend" && npm ci)
  fi
}

if [ "${1:-}" = "--check" ]; then
  ensure_data_files
  ensure_deps
  echo "[2/3] Running cold-start & determinism check + backend pytest coverage..."
  rm -rf "$ROOT_DIR/backend/artifacts/ml"
  (cd "$ROOT_DIR/backend" && uv run python scripts/verify_determinism.py)
  (cd "$ROOT_DIR/backend" && uv run pytest --cov --cov-report=term-missing)
  echo "[3/3] Running frontend smoke tests & production build..."
  (cd "$ROOT_DIR/frontend" && npm run test && npm run build)
  exit 0
fi

ensure_data_files
ensure_deps

if [ ! -f "$ROOT_DIR/.env" ] && [ -f "$ROOT_DIR/.env.example" ]; then
  echo "[env] No .env file found; using defaults from process environment / .env.example."
fi

BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  echo ""
  echo "Stopping Innovedam servers..."
  if [ -n "$FRONTEND_PID" ] && kill -0 "$FRONTEND_PID" 2>/dev/null; then
    kill "$FRONTEND_PID" 2>/dev/null || true
  fi
  if [ -n "$BACKEND_PID" ] && kill -0 "$BACKEND_PID" 2>/dev/null; then
    kill "$BACKEND_PID" 2>/dev/null || true
  fi
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "[2/3] Starting FastAPI backend on http://127.0.0.1:$BACKEND_PORT ..."
(
  cd "$ROOT_DIR/backend" && \
  INNOVEDAM_DATA_DIR="$DATA_DIR" \
  exec uv run uvicorn app.main:app --host 127.0.0.1 --port "$BACKEND_PORT"
) &
BACKEND_PID=$!

for _ in $(seq 1 90); do
  if curl -fsS "http://127.0.0.1:$BACKEND_PORT/health" >/dev/null 2>&1; then
    break
  fi
  if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
    echo "ERROR: Backend exited unexpectedly during startup." >&2
    exit 1
  fi
  sleep 1
done

if ! curl -fsS "http://127.0.0.1:$BACKEND_PORT/health" >/dev/null 2>&1; then
  echo "ERROR: Backend failed to respond on /health within timeout." >&2
  exit 1
fi

echo "[3/3] Starting Vite frontend on http://127.0.0.1:$FRONTEND_PORT ..."
(
  cd "$ROOT_DIR/frontend" && \
  BACKEND_PORT="$BACKEND_PORT" \
  exec npm run dev -- --host 127.0.0.1 --port "$FRONTEND_PORT" --strictPort
) &
FRONTEND_PID=$!

for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:$FRONTEND_PORT/" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

echo ""
echo "Innovedam 2.0 is ready:"
echo "  Dashboard UI : http://127.0.0.1:$FRONTEND_PORT"
echo "  Backend API  : http://127.0.0.1:$BACKEND_PORT/docs"
echo "Press Ctrl+C to stop both services."
echo ""

wait "$BACKEND_PID" "$FRONTEND_PID"
