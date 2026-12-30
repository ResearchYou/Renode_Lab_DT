"""D4: a log missing a trusted line is void, never FAIL and never pass."""
import gzip
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "model"))

import panel  # noqa: E402

DATA = Path(__file__).parent / "data"
with gzip.open(DATA / "l1s1-flown.panel.log.gz", "rt", encoding="ascii") as f:
    LINES = f.read().splitlines()
PLAN = json.loads((DATA / "l1s1.plan.json").read_text(encoding="ascii"))

CASES = [("cut", i) for i in range(1, 500)] + [
    ("no_stamp", 0), ("whole", 0), ("silent", 1), ("silent", 2),
]


@pytest.mark.parametrize("kind,arg", CASES)
def test_void_rules(kind, arg):
    assert len(LINES) == 500 and LINES[-1].endswith(" END")
    if kind == "cut":
        with pytest.raises(panel.Void):
            panel.evaluate(LINES[:arg], PLAN)
    elif kind == "no_stamp":
        no_stamp = list(LINES)
        del no_stamp[next(i for i, x in enumerate(no_stamp) if x.endswith(" STAMP"))]
        assert len(no_stamp) == 499
        with pytest.raises(panel.Void):
            panel.evaluate(no_stamp, PLAN)
    elif kind == "whole":
        result, meas, verdict = panel.evaluate(LINES, PLAN)
        assert verdict == "pass" and not any(result.values())
    else:
        level = arg
        plan = panel.draw(level, 1)
        log = panel.fly(plan, "silent")
        result, meas, verdict = panel.evaluate(log, plan)
        checks = panel.CHECKS1 if level == 1 else panel.CHECKS2
        failed = [c for c, why in result.items() if why]
        assert len(checks) == (6 if level == 1 else 14)
        assert verdict == "fail"
        assert len(failed) == (5 if level == 1 else 13)
        assert failed == [c for c in checks if c != "run-completes"]
