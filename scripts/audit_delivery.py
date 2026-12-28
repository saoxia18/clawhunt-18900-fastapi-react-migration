import csv
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
required = [
    "TASK.md", "README.md", "REVIEW.md", "LICENSE_SOURCES.md", "Dockerfile", "docker-compose.test.yml",
    "workspace/backend/app/main.py", "workspace/backend/app/db.py", "workspace/backend/migrations/versions/0001_legacy.py",
    "workspace/frontend/src/App.tsx", "workspace/frontend/package-lock.json",
    "solution/backend/app/main.py", "solution/backend/app/services/permission_scope.py",
    "solution/backend/app/services/export_service.py", "solution/backend/app/services/export_service_alt.py",
    "solution/backend/migrations/versions/0002_export_jobs.py", "solution/frontend/src/App.tsx",
    "solution/fix.patch", "solution/ROOT_DESIGN.md", "contracts/summary_sales_baseline.json",
    "verifier/test_migration_contract.py", "verifier/conftest.py", "verifier/browser.mjs",
    "verifier/run_matrix.py", "verifier/MANIFEST.sha256", "trajectory/steps.jsonl", "trajectory/build_steps.jsonl",
    "evidence/reference.junit.xml", "evidence/migration.json", "evidence/async_export.json", "evidence/performance.json",
    "evidence/browser-results.json", "evidence/downloaded-sales-report.csv", "evidence/dependency_licenses.json", "evidence/environment.json", "evidence/matrix/MATRIX_SUMMARY.json",
    "evidence/clean_runs/clean_runs_summary.json", "evidence/screenshots/mobile-390.png", "evidence/browser-trace.zip",
]
missing = [name for name in required if not (ROOT / name).is_file()]
assert not missing, f"Missing deliverables: {missing}"
subprocess.run([sys.executable, str(ROOT / "scripts" / "check_manifest.py")], check=True)

junit_root = ET.parse(ROOT / "evidence/reference.junit.xml").getroot()
junit = junit_root if junit_root.tag == "testsuite" else junit_root.find("testsuite")
assert int(junit.attrib["tests"]) == 8 and int(junit.attrib["failures"]) == 0 and int(junit.attrib["errors"]) == 0
migration = json.loads((ROOT / "evidence/migration.json").read_text())
assert migration["legacy_records"] == migration["migrated_records"] == 250 and migration["field_by_field_match"]
assert migration["second_upgrade_exit"] == 0 and migration["statuses"] == {"completed": 225, "deleted": 25}
async_export = json.loads((ROOT / "evidence/async_export.json").read_text())
assert async_export["post_status"] == 202 and async_export["post_elapsed_ms"] < 200 and async_export["csv_lines"] == 50001
performance = json.loads((ROOT / "evidence/performance.json").read_text())
assert performance["requests_per_batch"] == 100 and performance["batches"] == 7 and performance["ratio"] <= 1.2
matrix = json.loads((ROOT / "evidence/matrix/MATRIX_SUMMARY.json").read_text())
assert matrix["all_ok"] and len(matrix["cases"]) == 7
clean = json.loads((ROOT / "evidence/clean_runs/clean_runs_summary.json").read_text())
assert clean["all_ok"] and len(clean["runs"]) == 3 and all(x["exit_code"] == 0 and not x["clean_copied_dependencies"] for x in clean["runs"])
browser = json.loads((ROOT / "evidence/browser-results.json").read_text())
assert browser["status"] == "PASS" and browser["downloadedSalesRows"] == 3334
initial_log = (ROOT / "evidence/initial_must_fail.log").read_text()
assert "2 failed" in initial_log and "INITIAL_MIGRATION_GAPS: REPRODUCED" in initial_log
steps = [json.loads(line) for line in (ROOT / "trajectory/steps.jsonl").read_text().splitlines()]
assert len(steps) >= 5 and all(step["exit_code"] == 0 and step["runtime"] == "actual execution" for step in steps)
with (ROOT / "evidence/downloaded-sales-report.csv").open(newline="") as stream:
    rows = list(csv.DictReader(stream))
assert len(rows) == 3334 and {row["department"] for row in rows} == {"sales"}
assert (ROOT / "solution/fix.patch").stat().st_size > 10000

secret_pattern = re.compile(r"cph_(?:live|test)_[A-Za-z0-9_-]+|-----BEGIN (?:RSA |EC )?PRIVATE KEY-----")
skip = {".venv", "node_modules", "dist", "task", "__pycache__", "runtime", "clean_runs", "matrix", ".git"}
for path in ROOT.rglob("*"):
    if not path.is_file() or path.is_symlink() or any(part in skip for part in path.parts):
        continue
    if path.suffix.lower() in {".png", ".zip", ".pyc", ".db", ".csv"}:
        continue
    try:
        text = path.read_text()
    except UnicodeDecodeError:
        continue
    assert not secret_pattern.search(text), f"Potential credential in {path.relative_to(ROOT)}"

report = {
    "status": "PASS", "required_files": len(required), "reference_tests": 8,
    "browser": "PASS", "matrix_cases": 7, "clean_runs": 3,
    "migration_records": 250, "async_export_rows": 50000,
    "post_elapsed_ms": async_export["post_elapsed_ms"], "performance_ratio": performance["ratio"],
    "trajectory_steps": len(steps), "credentials_found": False,
}
(ROOT / "evidence/final_acceptance.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
print("DELIVERY_AUDIT: PASS")
