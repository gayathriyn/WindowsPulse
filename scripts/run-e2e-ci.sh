#!/usr/bin/env bash
# Starts the real backend and the built frontend, runs the Playwright suite,
# then stops both servers. Exit status is the Playwright exit status.
#
# Usage: bash scripts/run-e2e-ci.sh
# Requirements: backend/.venv (created and filled if missing), frontend/node_modules
# (npm ci), Playwright Chromium (npx playwright install chromium).
set -uo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
backend_log="${TMPDIR:-/tmp}/windowspulse-e2e-backend.log"
frontend_log="${TMPDIR:-/tmp}/windowspulse-e2e-frontend.log"

if [[ ! -x "$root/backend/.venv/bin/python" ]]; then
  python3 -m venv "$root/backend/.venv"
  "$root/backend/.venv/bin/python" -m pip install -q --upgrade pip
  "$root/backend/.venv/bin/python" -m pip install -q -r "$root/backend/requirements.txt"
fi

if [[ ! -d "$root/frontend/node_modules" ]]; then
  (cd "$root/frontend" && npm ci --no-audit --no-fund)
fi

cleanup() {
  if [[ -n "${BACKEND_PID:-}" ]]; then kill "$BACKEND_PID" 2>/dev/null || true; fi
  if [[ -n "${FRONTEND_PID:-}" ]]; then kill "$FRONTEND_PID" 2>/dev/null || true; fi
}
trap cleanup EXIT

(
  cd "$root/backend"
  exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
) >"$backend_log" 2>&1 &
BACKEND_PID=$!

if [[ ! -f "$root/frontend/.next/BUILD_ID" ]]; then
  (cd "$root/frontend" && npm run build) || exit 1
fi

(
  cd "$root/frontend"
  npm run start -- --port 3000 --hostname 127.0.0.1
) >"$frontend_log" 2>&1 &
FRONTEND_PID=$!

healthy=0
for _ in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1 \
     && curl -fsS http://127.0.0.1:3000/ >/dev/null 2>&1; then
    healthy=1
    break
  fi
  sleep 1
done
if [[ "$healthy" -ne 1 ]]; then
  echo "Servers did not become ready. Backend log:"
  tail -20 "$backend_log" || true
  echo "Frontend log:"
  tail -20 "$frontend_log" || true
  exit 1
fi

export E2E_BASE_URL="http://127.0.0.1:3000"
cd "$root/frontend"
npx playwright test
status=$?
exit "$status"
