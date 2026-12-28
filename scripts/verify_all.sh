#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
mkdir -p evidence/runtime evidence/screenshots
bash scripts/bootstrap.sh
.venv/bin/python scripts/check_manifest.py
bash verifier/initial_must_fail.sh
TARGET=solution TEST_DB_PATH="$ROOT/evidence/runtime/reference.db" .venv/bin/python -m pytest verifier -q --junitxml=evidence/reference.junit.xml | tee evidence/reference-tests.log
(cd solution/frontend && npm run build)
rm -f evidence/runtime/browser.db

DATABASE_URL="sqlite:///$ROOT/evidence/runtime/browser.db" EXPORT_DIR="$ROOT/evidence/runtime/browser_exports" .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --app-dir solution/backend > evidence/runtime/browser-api.log 2>&1 &
API_PID=$!
pushd solution/frontend > /dev/null
./node_modules/.bin/vite --host 127.0.0.1 --port 5173 > "$ROOT/evidence/runtime/browser-vite.log" 2>&1 &
VITE_PID=$!
popd > /dev/null
cleanup() {
  kill "$API_PID" "$VITE_PID" 2>/dev/null || true
}
trap cleanup EXIT
.venv/bin/python - <<'PY'
import time, urllib.request
for url in ("http://127.0.0.1:8000/api/health", "http://127.0.0.1:5173"):
    for _ in range(150):
        try:
            with urllib.request.urlopen(url, timeout=.5) as response:
                if response.status == 200:
                    break
        except Exception:
            pass
        time.sleep(.1)
    else:
        raise SystemExit(f"Service did not start: {url}")
PY
node verifier/browser.mjs | tee evidence/browser-tests.log
.venv/bin/python verifier/run_matrix.py | tee evidence/matrix-console.log
.venv/bin/python scripts/record_trajectory.py verify_all "bash scripts/verify_all.sh" 0
echo "OVERALL: PASS"
