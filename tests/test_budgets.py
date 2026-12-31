"""The processor budgets of grade.py are three times the polling driver's use, up to the next 10 s."""
from __future__ import annotations

import json
import math
from pathlib import Path

import grade

ROOT = Path(__file__).resolve().parents[1]


def test_each_budget_is_three_times_the_polling_drivers_use_up_to_the_next_10_s():
    doc = json.loads((ROOT / "docs" / "budgets.json").read_text())
    for (level, run), (budget, wall) in grade.LIMITS.items():
        used = doc["worst_cpu_seconds"][f"{level}{run}"]
        assert budget == math.ceil(3 * used / 10) * 10, (level, run, used)
        assert wall > budget
