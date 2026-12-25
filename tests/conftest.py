"""Paths for the tests: the harness, the host twin, and labkit from the hub (LABKIT_DIR overrides)."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(os.environ.get("LABKIT_DIR", Path.home() / "Renode_Lab_DT-factory/factory/kit"))
sys.path[:0] = [str(ROOT / part) for part in ("trusted/model", "trusted/tools", "trusted/native", "tests/host_twin", "tests/mutations")] + [str(KIT)]
