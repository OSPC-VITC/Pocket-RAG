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

# --- Frontend node dependencies ---
if [ ! -d frontend/node_modules ]; then
  cd frontend
  npm install
  cd ..
fi

# --- Start frontend dev server ---
cd frontend
echo "▶️  Starting frontend dev server (http://localhost:5173)"
npm run dev
