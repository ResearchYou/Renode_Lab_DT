"""Paths for the tests: the trusted model, the tools, and budget.py from the factory hub."""

import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HUB = Path(os.environ.get("CARPATSAT_HUB", Path.home() / "Renode_Lab_DT-factory/factory/plans/carpatsat"))
KIT = Path(os.environ.get("LABKIT_DIR", Path.home() / "Renode_Lab_DT-factory/factory/kit"))
sys.path[:0] = [str(ROOT / "trusted/model"), str(ROOT / "trusted/tools"), str(HUB), str(KIT)]

import budget  # noqa: E402
import cs_plan  # noqa: E402

# The hub's budget.py brought to the cs12 plant (the patch proposed to the hub does this).
budget.SPEED, budget.T_SUN, budget.T_ECL = cs_plan.SPEED, cs_plan.T_SUN, cs_plan.T_ECL
budget.FLOOR, budget.SHARE = cs_plan.FLOOR, 35.0
budget.BASE, budget.ADCS, budget.HEATER, budget.PAYLOAD = (
    cs_plan.BASE, cs_plan.ADCS, cs_plan.HEATER, cs_plan.PAYLOAD)


def _draw(seed):
    r = random.Random(seed)
    return dict(p_sun=r.uniform(*cs_plan.P_SUN_RANGE), cap=r.uniform(*cs_plan.CAP_RANGE),
                bias=r.uniform(-1, 1), load=r.uniform(0.96, 1.04),
                soc0=r.uniform(43.0, 44.5), t0=r.uniform(8.0, 10.0), rng=r)


def _eclipse_need():
    return (cs_plan.BASE + cs_plan.ADCS + cs_plan.HEATER) * cs_plan.T_ECL * cs_plan.SPEED \
        / cs_plan.CAP_RANGE[0] * 100


def _gate(margin, hyst=2.0):
    level = cs_plan.FLOOR + _eclipse_need() + margin
    return lambda rep, sun, tte, on: rep >= (level - hyst if on else level)


def _predictive(margin):
    level = cs_plan.FLOOR + _eclipse_need() + margin

    def f(rep, sun, tte, on):
        gain_after = (cs_plan.P_SUN_RANGE[0] - (cs_plan.BASE + cs_plan.ADCS) * 1.04) * \
            max(0, tte - 1.0) * cs_plan.SPEED / cs_plan.CAP_RANGE[1] * 100
        return rep + gain_after >= level + (0 if on else 1.0)
    return f


budget.draw = _draw
budget.eclipse_need = _eclipse_need
budget.gate = _gate
budget.predictive = _predictive
