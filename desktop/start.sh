#!/usr/bin/env bash
# Start OwlMate on this Mac. First run: sets up Python, builds the screens (needs Node 22+), then starts.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x .venv/bin/python ]; then
  echo "Setting up Python (first time only)..."
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi

if [ ! -f ui/out/index.html ]; then
  if ! command -v npm >/dev/null 2>&1; then
    echo "The screens need building once, and that needs Node 22 or newer (https://nodejs.org)."
    exit 1
  fi
  echo "Building the screens (first time only)..."
  (cd ui && npm install --no-audit --no-fund && npm run build)
fi

exec .venv/bin/python -m owlmate_local "$@"
