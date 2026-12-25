import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "trusted" / part) for part in ("harness", "tools", "common")]
sys.path.append(os.environ.get("LABKIT", "/opt/labkit"))
