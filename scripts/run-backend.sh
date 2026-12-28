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

# --- Install backend requirements ---
pip install -r backend/requirements.txt

# --- .env check ---
if [ ! -f .env ]; then
  echo "⚠️  WARNING: .env file not found. Copy .env.example if needed."
fi

# --- Start backend server ---
echo "▶️  Starting backend server"
cd backend

# Try common entry points
if [ -f backend/app.py ]; then
  python -m uvicorn app:app --host 0.0.0.0 --port 8000
elif [ -f backend/main.py ]; then
  python -m uvicorn main:app --host 0.0.0.0 --port 8000
else
  echo "❌ No backend entry point found (expected app.py or main.py)."
  echo "   Add one of those files or adjust the script."
  exit 1
fi
