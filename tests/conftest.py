"""Paths for the tests: the trusted model, the tools, and budget.py from the factory hub."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HUB = Path(os.environ.get("CARPATSAT_HUB", Path.home() / "Renode_Lab_DT-factory/factory/plans/carpatsat"))
KIT = Path(os.environ.get("LABKIT_DIR", Path.home() / "Renode_Lab_DT-factory/factory/kit"))
sys.path[:0] = [str(ROOT / "trusted/model"), str(ROOT / "trusted/tools"), str(HUB), str(KIT)]
