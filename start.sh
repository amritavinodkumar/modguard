#!/usr/bin/env bash
# Start MODGUARD backend (port 8000) and frontend (port 5173) for local development.
set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT/backend"
if [ ! -d .venv ]; then python3 -m venv .venv && .venv/bin/pip install -r requirements.txt; fi
if [ ! -f .env ]; then
  sed "s|SECRET_KEY=change-me-to-a-long-random-string|SECRET_KEY=$(python3 -c 'import secrets;print(secrets.token_urlsafe(48))')|" .env.example > .env
fi
.venv/bin/uvicorn app.main:app --reload --port 8000 &
BACK=$!
cd "$ROOT/frontend"
[ -d node_modules ] || npm install
npx vite --port 5173 &
FRONT=$!
trap "kill $BACK $FRONT" INT TERM
echo "MODGUARD running → http://localhost:5173  (API docs: http://localhost:8000/docs)"
wait
