"""Paths for the tests: the trusted tools, the host copy of tm24.py, and labkit from the hub."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HUB = Path(os.environ.get("TIDEMARK_HUB", Path.home() / "Renode_Lab_DT-factory/factory/plans/tidemark"))
KIT = Path(os.environ.get("LABKIT_DIR", Path.home() / "Renode_Lab_DT-factory/factory/kit"))
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "trusted/tools"), str(ROOT / "trusted/native"), str(KIT)]