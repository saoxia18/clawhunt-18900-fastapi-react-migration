import json
import shutil
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "evidence" / "clean_runs"
BASE.mkdir(parents=True, exist_ok=True)
results = []

for index in range(1, 4):
    run_dir = BASE / f"run{index}"
    task_dir = run_dir / "task"
    if run_dir.exists():
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True)
    shutil.copytree(
        ROOT, task_dir,
        ignore=shutil.ignore_patterns(".venv", "node_modules", "dist", "evidence", "__pycache__", ".git", ".DS_Store", "exports", "*.db"),
    )
    started = time.time()
    result = subprocess.run(
        ["bash", "scripts/verify_all.sh"], cwd=task_dir, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600,
    )
    duration = time.time() - started
    (run_dir / "verify_all_full.log").write_text(result.stdout)
    record = {"run": index, "exit_code": result.returncode, "duration_seconds": round(duration, 2), "clean_copied_dependencies": False, "task_dir": str(task_dir)}
    results.append(record)
    print(f"CLEAN_RUN_{index}: exit={result.returncode} duration={duration:.1f}s", flush=True)
    if result.returncode != 0:
        print(result.stdout[-8000:])
        break

summary = {"all_ok": len(results) == 3 and all(item["exit_code"] == 0 for item in results), "runs": results}
(BASE / "clean_runs_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
if not summary["all_ok"]:
    raise SystemExit("CLEAN_RUNS: FAIL")
print("CLEAN_RUNS: PASS (3/3)")
