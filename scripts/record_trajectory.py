import datetime
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
step = sys.argv[1] if len(sys.argv) > 1 else "step"
command = sys.argv[2] if len(sys.argv) > 2 else ""
exit_code = int(sys.argv[3]) if len(sys.argv) > 3 else 0
record = {"timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(), "step": step, "command": command, "exit_code": exit_code, "runtime": "actual execution"}
path = ROOT / "trajectory" / "steps.jsonl"
path.parent.mkdir(exist_ok=True)
with path.open("a") as stream:
    stream.write(json.dumps(record, ensure_ascii=False) + "\n")
