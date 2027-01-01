"""The plan text holds what solar.draw drew, and the policy cfg header holds solar.cfg."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
sys.path.insert(0, str(ROOT / "trusted" / "model"))
import gen_plan  # noqa: E402
import solar  # noqa: E402

CASES = [(level, seed) for level in (1, 2) for seed in (1, 2, 3)]


@pytest.mark.parametrize("level,seed", CASES)
def test_plan_text_is_the_draw(level, seed):
    plan = solar.draw(level, seed)
    back = gen_plan.parse(gen_plan.text(plan, seed, 1))
    assert back["level"] == plan["level"]
    assert len(back["runs"]) == len(plan["runs"])
    for a, b in zip(plan["runs"], back["runs"]):
        for name in ("panel", "nstr", "v0", "kv", "rbat", "kt", "rc",
                     "noise_seed", "fault", "f_t0", "f_t1", "full"):
            assert getattr(a, name) == getattr(b, name), name
        assert a.ts == b.ts and a.gs == b.gs
        assert a.edges == b.edges and a.shadows == b.shadows


@pytest.mark.parametrize("level,seed", CASES)
def test_plan_with_a_selected_panel_is_still_the_draw(level, seed):
    plan = solar.draw(level, seed)
    panel = "AB"[0] if level == 1 else "S"
    back = gen_plan.parse(gen_plan.text(plan, seed, 1, panel))
    assert [r.panel for r in back["runs"]] == [r.panel for r in plan["runs"]]


def test_cut_plan_is_refused():
    text = gen_plan.text(solar.draw(1, 1))
    with pytest.raises(ValueError):
        gen_plan.parse(text[:-5])
    with pytest.raises(ValueError):
        gen_plan.parse(text.replace("HCPLAN 1", "HCPLAN 2", 1))


def test_the_host_model_used_is_the_trees_own_copy():
    assert Path(solar.__file__).resolve() == ROOT / "trusted" / "model" / "solar.py"
    for name in ("solar.py", "solar.h", "plant.c", "designs.c"):
        assert (ROOT / "trusted" / "model" / name).is_file()


@pytest.mark.parametrize("level,row", [(l, r) for l in (1, 2)
                                       for r in gen_plan.POLICY_ROWS[l]])
def test_cfg_header_is_solar_cfg(level, row):
    text = gen_plan.cfg_header(level, row)
    got = {k: int(v) for k, v in re.findall(r"\.(\w+)\s*=\s*(-?\d+)", text)}
    want = gen_plan.design_cfg(level, row)
    assert got == want


def test_policy_rows_are_the_brief_rows():
    assert gen_plan.POLICY_ROWS[1] == [
        "reference", "slowest_speed", "silent", "fixed_duty", "no_charge_limit",
        "off_at_limit_for_good"]
    assert gen_plan.POLICY_ROWS[2] == [
        "reference", "sweep_when_steady", "silent", "sweep_upper_half",
        "no_battery_protection", "duty_zero_enable_left", "restart_at_once"]
