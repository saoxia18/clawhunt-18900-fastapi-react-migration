#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PYTHON_BIN="${PYTHON_BIN:-python3.11}"
if [[ ! -x .venv/bin/python ]]; then
  uv venv .venv --python "$PYTHON_BIN"
fi
uv pip install --python .venv/bin/python -r solution/backend/requirements.lock
if [[ ! -f solution/frontend/package-lock.json ]]; then
  echo "Missing package-lock.json" >&2
  exit 1
fi
if [[ ! -d solution/frontend/node_modules ]]; then
  (cd solution/frontend && npm ci --include=dev)
fi
if [[ ! -e verifier/node_modules ]]; then
  ln -s ../solution/frontend/node_modules verifier/node_modules
fi
solution/frontend/node_modules/.bin/playwright install chromium
