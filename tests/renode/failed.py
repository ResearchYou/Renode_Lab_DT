"""The failed check ids of a results.json and its metrics, on one line."""

import json
import sys
from pathlib import Path

doc = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
print(",".join(sorted(c["id"] for c in doc["checks"] if not c["passed"])) or "-",
      *(f"[{m['name']}: {m['value']} {m['unit']}]" for m in doc.get("metrics", [])))
