from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# labkit lives in the image at /opt/labkit; elsewhere LABKIT names the directory above it.
for path in (ROOT / "harness", ROOT / "tests" / "native", Path(os.environ.get("LABKIT", "/opt/labkit"))):
    sys.path.insert(0, str(path))
