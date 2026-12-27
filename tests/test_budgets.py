"""The processor budgets of grade.py are twice the polling driver's use, rounded up to 10 s."""
from __future__ import annotations

import json
import math
from pathlib import Path

import grade

ROOT = Path(__file__).resolve().parents[1]


def test_each_budget_is_twice_the_polling_drivers_use_rounded_up_to_10_s():
    doc = json.loads((ROOT / "docs" / "budgets.json").read_text())
    for (level, run), (budget, wall) in grade.LIMITS.items():
        used = doc["worst_cpu_seconds"][f"{level}{run}"]
        assert budget == math.ceil(2 * used / 10) * 10, (level, run, used)
        assert wall > budget
