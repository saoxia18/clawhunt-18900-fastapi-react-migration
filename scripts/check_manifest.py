import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASK_ROOT = Path(__import__("os").environ.get("TASK_ROOT", ROOT))
manifest = TASK_ROOT / "verifier" / "MANIFEST.sha256"
failures = []
for line in manifest.read_text().splitlines():
    expected, relative = line.split("  ", 1)
    path = TASK_ROOT / relative
    if not path.is_file():
        failures.append(f"MISSING {relative}")
        continue
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        failures.append(f"MISMATCH {relative}")
if failures:
    print("\n".join(failures))
    print("VERIFIER_MANIFEST: FAIL")
    sys.exit(1)
print(f"VERIFIER_MANIFEST: PASS ({len(manifest.read_text().splitlines())} files)")
