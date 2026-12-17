#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PYTHONPATH="${ROOT_DIR}/packages/core/src:${ROOT_DIR}/packages/ingest/src:${ROOT_DIR}/packages/hazards/src:${ROOT_DIR}/packages/twin/src:${ROOT_DIR}/packages/safepath/src:${ROOT_DIR}/packages/api/src:${PYTHONPATH:-}"

cleanup() {
  echo "Stopping PRITHVI dev servers..."
  kill "${API_PID:-}" "${WEB_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

"${ROOT_DIR}/.venv/bin/uvicorn" prithvi_api.app:app --host 127.0.0.1 --port 8000 --reload &
API_PID=$!

(cd "${ROOT_DIR}/apps/web" && npm run dev -- --host 127.0.0.1 --port 5173) &
WEB_PID=$!

wait "${API_PID}" "${WEB_PID}"
