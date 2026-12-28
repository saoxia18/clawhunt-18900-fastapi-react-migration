#!/usr/bin/env bash
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
mkdir -p evidence/runtime
set +e
TARGET=workspace TEST_DB_PATH="$ROOT/evidence/runtime/initial.db" .venv/bin/python -m pytest -q \
  verifier/test_migration_contract.py::test_history_migration_250_records_idempotent \
  verifier/test_migration_contract.py::test_async_export_nonblocking_50000_rows \
  > evidence/initial_must_fail.log 2>&1
STATUS=$?
set -e
cat evidence/initial_must_fail.log
if [[ $STATUS -eq 0 ]]; then
  echo "Initial workspace unexpectedly passed migration and async export checks" >&2
  exit 1
fi
for test_id in test_history_migration_250_records_idempotent test_async_export_nonblocking_50000_rows; do
  if ! grep -q "$test_id" evidence/initial_must_fail.log; then
    echo "Missing expected failing test: $test_id" >&2
    exit 1
  fi
done
echo "INITIAL_MIGRATION_GAPS: REPRODUCED (expected non-zero pytest exit $STATUS)" | tee -a evidence/initial_must_fail.log
