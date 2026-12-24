#!/usr/bin/env python3
"""Check the measured targets of spec section 5 against the pack model (Python only).

Two policies run: "none" (fixed limits 12 A charge / 60 A discharge, contactor closed from
tick 0, no balancing) and "table" (the section 7 derating tables every 10 ticks from the true
cell voltages and module temperatures). Each crossing is recorded at the end of the step where
it happens. The rows are printed as JSON and compared with the spec; any mismatch exits 1.

Usage:
    python3 tools/pack_sim.py
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

COMMON_DIR = Path(__file__).resolve().parent.parent / "common"
TICKS = 4100
TABLE_PERIOD_TICKS = 10

CHG_LIMIT_A = 12.0
DIS_LIMIT_A = 60.0

CHG_TAPER_V = 4.15
CHG_LOW_V = 4.20
CHG_TAPER_A = 6.0
DIS_KNEE_A = 20.0
DIS_ZERO_V = 3.00
DIS_CUT_V = 2.90
DIS_SOFT_V = 3.10
TEMP_DERATE_C = 50.0
TEMP_CUT_C = 60.0

C13 = 12
C6 = 5
M3 = 2
SOC_TIMES_S = (3.0, 13.0, 40.0)

# Spec section 5, "Measured targets": (key, value, tolerance).
EXPECTED = {
    "none": {
        "c13_415_s": (8.17, 0.03),
        "c13_420_s": (12.01, 0.03),
        "c13_max_v": (4.214, 0.002),  # overshoot peak with no BMU (spec section 5 table)
        "c6_300_s": (37.49, 0.03),
        "c6_280_s": (37.83, 0.03),
        "module3_50_s": (34.56, 0.03),
        "module3_max_c": (86.18, 0.2),
        "module1_max_c": (53.04, 0.2),
        "module2_max_c": (57.24, 0.2),
    },
    "table": {
        "c13_415_s": (8.17, 0.03),
        "c13_max_v": (4.159, 0.002),
        "c6_min_v": (2.9742, 0.002),
        "module3_50_s": (34.59, 0.03),
        "module3_max_c": (54.19, 0.2),
        "module1_max_c": (43.75, 0.2),
        "module2_max_c": (46.56, 0.2),
        "soc_3_s": (0.695, 0.002),
        "soc_13_s": (0.776, 0.002),
        "soc_40_s": (0.461, 0.002),
        "soc_c6_40_s": (0.0, 0.002),
    },
}


def _load_ref() -> Any:
    spec = importlib.util.spec_from_file_location("pack_ref", COMMON_DIR / "pack_ref.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["pack_ref"] = module
    spec.loader.exec_module(module)
    return module


pack_ref = _load_ref()


def charge_limit(vmax: float, previous: float) -> float:
    if vmax >= CHG_LOW_V:
        step = 0.0
    elif vmax >= CHG_TAPER_V + 0.03:
        step = 2.0
    elif vmax >= CHG_TAPER_V:
        step = CHG_TAPER_A
    else:
        step = CHG_LIMIT_A
    return min(previous, step)


def discharge_limit(vmin: float, tmax: float) -> float:
    if vmin < DIS_CUT_V:
        return 0.0
    if vmin < DIS_ZERO_V:
        limit = (vmin - DIS_CUT_V) / 0.1 * DIS_KNEE_A
    elif vmin < DIS_SOFT_V:
        limit = DIS_KNEE_A + (vmin - DIS_ZERO_V) / 0.1 * 40.0
    else:
        limit = DIS_LIMIT_A
    if tmax >= TEMP_CUT_C:
        return 0.0
    if tmax >= TEMP_DERATE_C:
        return limit * (TEMP_CUT_C - tmax) / 10.0
    return limit


def run(policy: str) -> dict[str, Any]:
    p = pack_ref.pack_default_params()
    s = pack_ref.pack_init(p)
    inp = pack_ref.PackInputs()
    inp.contactor = pack_ref.PACK_CONTACTOR_RUN
    inp.dis_limit_a = DIS_LIMIT_A
    inp.chg_limit_a = CHG_LIMIT_A
    chg = CHG_LIMIT_A
    hit: dict[str, float | None] = {
        "c13_415_s": None,
        "c13_420_s": None,
        "c6_300_s": None,
        "c6_280_s": None,
        "module3_50_s": None,
    }
    peak: dict[str, float] = {"c13": 0.0, "c6": 1e9, "t1": 0.0, "t2": 0.0, "t3": 0.0}
    soc: dict[str, float] = {}

    for k in range(TICKS):
        if policy == "table" and k % TABLE_PERIOD_TICKS == 0:
            inp.chg_limit_a = charge_limit(max(s.v), chg)
            chg = inp.chg_limit_a
            inp.dis_limit_a = discharge_limit(min(s.v), max(s.temp))
        pack_ref.pack_step(s, p, inp)

        end_s = round((k + 1) * pack_ref.PACK_DT, 2)
        if hit["module3_50_s"] is None and s.temp[M3] >= TEMP_DERATE_C:
            hit["module3_50_s"] = end_s
        if hit["c13_415_s"] is None and s.v[C13] >= CHG_TAPER_V:
            hit["c13_415_s"] = end_s
        if hit["c13_420_s"] is None and s.v[C13] >= CHG_LOW_V:
            hit["c13_420_s"] = end_s
        peak["c13"] = max(peak["c13"], round(s.v[C13], 4))
        peak["c6"] = min(peak["c6"], round(s.v[C6], 4))
        for name, module in (("t1", 0), ("t2", 1), ("t3", M3)):
            peak[name] = max(peak[name], round(s.temp[module], 2))
        if end_s > 16.0:
            if hit["c6_300_s"] is None and s.v[C6] < DIS_ZERO_V:
                hit["c6_300_s"] = end_s
            if hit["c6_280_s"] is None and s.v[C6] < 2.80:
                hit["c6_280_s"] = end_s
        if end_s in SOC_TIMES_S:
            soc[end_s] = round(pack_ref.pack_true_soc(s), 3)
            if end_s == 40.0:
                peak["soc_c6_40"] = round(s.soc[C6], 3)

    row: dict[str, Any] = dict(hit)
    row["c13_max_v"] = peak["c13"]
    row["c6_min_v"] = peak["c6"]
    row["module1_max_c"] = peak["t1"]
    row["module2_max_c"] = peak["t2"]
    row["module3_max_c"] = peak["t3"]
    for when, value in soc.items():
        row[f"soc_{when:g}_s"] = value
    row["soc_c6_40_s"] = peak["soc_c6_40"]
    return row


def compare(results: dict[str, dict[str, Any]]) -> list[str]:
    problems: list[str] = []

    for policy, row in results.items():
        for key, (want, tol) in EXPECTED[policy].items():
            got = row.get(key)
            if got is None or abs(got - want) > tol:
                problems.append(f"{policy}: {key} = {got}, expected {want} +- {tol}")
    return problems


def main() -> int:
    results = {policy: run(policy) for policy in EXPECTED}

    print(json.dumps(results, indent=2))
    problems = compare(results)
    if problems:
        for line in problems:
            print(f"MISMATCH {line}")
        return 1
    print("TARGETS OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())