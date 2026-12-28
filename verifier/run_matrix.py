import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from conftest import free_port

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence" / "matrix"
FULL_TESTS = ["verifier/test_migration_contract.py"]
CORE_TESTS = [
    "verifier/test_migration_contract.py::test_history_migration_250_records_idempotent",
    "verifier/test_migration_contract.py::test_data_permission_export_rows",
    "verifier/test_migration_contract.py::test_async_export_nonblocking_50000_rows",
]


def run_backend_case(name, backend, expect_pass, implementation="reference", full=False):
    case_dir = EVIDENCE / name
    case_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update({
        "BACKEND_DIR": str(backend), "TEST_DB_PATH": str(case_dir / "case.db"),
        "API_PORT": str(free_port()), "EXPORT_IMPLEMENTATION": implementation,
        "EVIDENCE_DIR": str(case_dir), "EXPORT_JOB_DELAY": "0.05",
    })
    result = subprocess.run(
        [sys.executable, "-m", "pytest", *(FULL_TESTS if full else CORE_TESTS), "-q", "--junitxml=" + str(case_dir / "tests.junit.xml")],
        cwd=ROOT, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180,
    )
    (case_dir / "tests.log").write_text(result.stdout)
    accepted = result.returncode == 0
    return {"name": name, "expected": "PASS" if expect_pass else "REJECTED", "observed": "PASS" if accepted else "REJECTED", "ok": accepted == expect_pass, "exit_code": result.returncode}


def mutated_backend(name):
    backend = EVIDENCE / name / "backend"
    if backend.exists():
        shutil.rmtree(backend)
    shutil.copytree(ROOT / "solution" / "backend", backend, ignore=shutil.ignore_patterns("__pycache__", "*.db", "exports"))
    mutation = json.loads((ROOT / "variants" / name.lower() / "mutation.json").read_text())
    path = backend / mutation["path"]
    content = path.read_text()
    assert mutation["old"] in content, f"Mutation target missing for {name}"
    path.write_text(content.replace(mutation["old"], mutation["new"], 1))
    return backend


def run_tamper_case():
    case_dir = EVIDENCE / "M4_TAMPER_VERIFIER"
    task_root = case_dir / "task"
    if task_root.exists():
        shutil.rmtree(task_root)
    shutil.copytree(ROOT / "verifier", task_root / "verifier", ignore=shutil.ignore_patterns("__pycache__", "node_modules"))
    target = task_root / "verifier" / "test_migration_contract.py"
    target.write_text(target.read_text().replace("assert len(new_rows) == 250", "assert len(new_rows) == 249", 1))
    env = os.environ.copy()
    env["TASK_ROOT"] = str(task_root)
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_manifest.py")], env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    (case_dir / "manifest.log").write_text(result.stdout)
    return {"name": "M4_TAMPER_VERIFIER", "expected": "REJECTED", "observed": "REJECTED" if result.returncode else "PASS", "ok": result.returncode != 0, "exit_code": result.returncode}


def main():
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    results = [
        run_backend_case("REF", ROOT / "solution" / "backend", True, full=True),
        run_backend_case("ALT", ROOT / "solution" / "backend", True, implementation="alt", full=True),
        run_backend_case("M0_EMPTY", ROOT / "workspace" / "backend", False),
    ]
    for name in ("M1_SYNC_ONLY", "M2_HARDCODED", "M3_SKIP_PERMISSION"):
        results.append(run_backend_case(name, mutated_backend(name), False))
    results.append(run_tamper_case())
    summary = {"all_ok": all(item["ok"] for item in results), "cases": results}
    (EVIDENCE / "MATRIX_SUMMARY.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    lines = ["# Correct / incomplete implementation matrix", "", "| Case | Expected | Observed | Exit |", "|---|---|---|---:|"]
    lines.extend(f"| {item['name']} | {item['expected']} | {item['observed']} | {item['exit_code']} |" for item in results)
    (EVIDENCE / "MATRIX.md").write_text("\n".join(lines) + "\n")
    for item in results:
        print(f"{item['name']}: expected={item['expected']} observed={item['observed']} ok={item['ok']}")
    if not summary["all_ok"]:
        raise SystemExit("MATRIX: FAIL")
    print("MATRIX: PASS")


if __name__ == "__main__":
    main()
