#!/usr/bin/env bash
set -euo pipefail

# Repo root directory
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# --- Python virtual environment ---
if [ ! -d .venv ]; then
  python -m venv .venv
fi

# Choose activate script for the platform
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || "$(uname -s)" == "Windows"* ]]; then
  ACTIVATE=".venv/Scripts/activate"
else
  ACTIVATE=".venv/bin/activate"
fi

# shellcheck source=/dev/null
source "$ACTIVATE"

# --- Install backend Python requirements ---
pip install -r backend/requirements.txt

# --- .env warning ---
if [ ! -f .env ]; then
  echo "⚠️  WARNING: .env file not found. Copy .env.example if needed."
fi

# --- Frontend node modules ---
if [ ! -d frontend/node_modules ]; then
  cd frontend
  npm install
  cd ..
fi

# --- Helper: start backend with prefix ---
start_backend() {
  cd backend
  if [ -f backend/app.py ]; then
    python -m uvicorn app:app --host 0.0.0.0 --port 8000 2>&1 | while IFS= read -r line; do echo "Backend: $line"; done
  elif [ -f backend/main.py ]; then
    python -m uvicorn main:app --host 0.0.0.0 --port 8000 2>&1 | while IFS= read -r line; do echo "Backend: $line"; done
  else
    echo "Backend: no entry point found (expected app.py or main.py)."
  fi
}

# --- Helper: start frontend with prefix ---
start_frontend() {
  cd frontend
  echo "Frontend: starting dev server at http://localhost:5173"
  npm run dev 2>&1 | while IFS= read -r line; do echo "Frontend: $line"; done
}

# --- Start both concurrently in the background ---
start_backend &
BACKEND_PID=$!
start_frontend &
FRONTEND_PID=$!

# --- Clean shutdown on Ctrl+C / SIGTERM ---
trap 'kill "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null; exit 1' INT TERM

# --- Wait for both children ---
wait "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null
