"""Paths for the tests: the trusted model, the tools, and budget.py from the factory hub."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HUB = Path(os.environ.get("CARPATSAT_HUB", Path.home() / "Renode_Lab_DT-factory/factory/plans/carpatsat"))
KIT = Path(os.environ.get("LABKIT_DIR", Path.home() / "Renode_Lab_DT-factory/factory/kit"))
sys.path[:0] = [str(ROOT / "trusted/model"), str(ROOT / "trusted/tools"), str(HUB), str(KIT)]

import budget  # noqa: E402
import cs_plan  # noqa: E402

# The hub's budget.py at the compression of the scenario (the patch proposed to the hub does this).
budget.SPEED, budget.T_SUN, budget.T_ECL = cs_plan.SPEED, cs_plan.T_SUN, cs_plan.T_ECL
