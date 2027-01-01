"""judge.py on logs flown in Renode (tests/data, see its README) and on the host model's."""
import gzip
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
import gen_plan  # noqa: E402
import judge  # noqa: E402
from gen_plan import yard  # noqa: E402

DATA = ROOT / "tests" / "data"


def flown(name):
    with gzip.open(DATA / f"{name}.log.gz", "rt", encoding="ascii") as f:
        return f.read().splitlines()


def plan_of(name):
    level, seed = name.split("_")[0][1:].split("s")
    return yard.draw(int(level), int(seed))


@pytest.mark.parametrize("name", ["l1s1_reference", "l2s1_reference", "l1s1_answer_last", "l2s1_answer_last"])
def test_a_flown_accepted_design_passes(name):
    verdict, bad, why = judge.judge(flown(name), plan_of(name))
    assert (verdict, bad) == ("pass", ()), why


@pytest.mark.parametrize("name,row", [("l1s1_no_point_stop", "no_point_stop"),
                                      ("l2s1_release_without_next", "release_without_next")])
def test_a_flown_wrong_row_fails_what_the_host_model_fails(name, row):
    plan = plan_of(name)
    verdict, bad, _ = judge.judge(flown(name), plan)
    assert verdict == "fail"
    assert bad == judge.judge(yard.fly(plan, row), plan)[1]


@pytest.mark.parametrize("name", ["l1s1_reference", "l2s1_reference"])
def test_a_log_cut_before_end_is_void(name):
    lines = flown(name)
    for cut in (len(lines) // 2, len(lines) - 1):
        assert judge.judge(lines[:cut], plan_of(name))[0] == "void"


@pytest.mark.parametrize("level", [1, 2])
def test_calibration_on_the_host_model(level):
    plan = yard.draw(level, 1)
    assert judge.judge(yard.fly(plan, "reference"), plan)[0] == "pass"
    # SPEC section 6: silent firmware fails every check but run-completes
    assert set(judge.judge(yard.fly(plan, "silent"), plan)[1]) == set(yard.CHECKS[level]) - {"run-completes"}
