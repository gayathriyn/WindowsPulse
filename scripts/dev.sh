#!/usr/bin/env bash
# Development helper for Linux and macOS. Windows users should use the .ps1 scripts.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ ! -d "$root/backend/.venv" ]]; then
  python3 -m venv "$root/backend/.venv"
fi
"$root/backend/.venv/bin/pip" install -q -r "$root/backend/requirements.txt"

if [[ ! -d "$root/frontend/node_modules" ]]; then
  (cd "$root/frontend" && npm install)
fi

(cd "$root/backend" && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 &)
(cd "$root/frontend" && npm run dev -- --port 3000)

trap 'kill 0' EXIT
