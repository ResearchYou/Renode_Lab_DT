#!/usr/bin/env python3
"""Python mirror of plant_model.c (spec section 4).

Same names, same order, same constants as the C model. test_plant_equivalence.py asserts that
both produce bit-identical traces, so every step must follow the C code literally.

Usage:
    python3 plant_ref.py A      # print the CSV trace of script A
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Any

PLANT_DT = 0.01
PLANT_TANK_AREA_M2 = 6.0
PLANT_LEVEL_MAX_MM = 2400.0
PLANT_LEVEL_START_MM = 1500.0
PLANT_LEVEL_DRY_MM = 300.0
PLANT_PUMP_LPM_PER_PCT = 8.0
PLANT_FLOW_TAU_S = 0.5
PLANT_SPEED_HOT_PCT = 90
PLANT_SPEED_MAX_PCT = 100
PLANT_DOSE_MAX_ML_H = 400
PLANT_CL_START_MG_L = 0.70
PLANT_CL_DECAY = 0.012
PLANT_CL_DEMAND_STEP_S = 17.0
PLANT_CL_DEMAND_STEP = 0.058
PLANT_CL_VOLUME_L = 7750.0
PLANT_CL_RATE_FACTOR = 30.0
PLANT_CL_REPORT_HIGH_S = 1.0
PLANT_CL_REPORT_DIP_S = 4.2
PLANT_CL_REPORT_DIP_END_S = 4.9
PLANT_CL_REPORT_HIGH_END_S = 5.8
PLANT_CL_REPORT_HIGH_X100 = 499
PLANT_CL_REPORT_DIP_X100 = 380
PLANT_CL_REPORT_AT_HIGH_S = 15.2
PLANT_CL_REPORT_AT_LOW_S = 16.0
PLANT_CL_REPORT_AT_HIGH_X100 = 100
PLANT_CL_REPORT_AT_LOW_X100 = 50
PLANT_CL_REPORT_LOW = 17.0
PLANT_CL_REPORT_UNDER_S = 19.0
PLANT_CL_REPORT_LOW_END = 20.0
PLANT_CL_REPORT_LOW_X100 = 20
PLANT_CL_REPORT_UNDER_X100 = 47
PLANT_CL_REPORT_LATE_S = 27.6
PLANT_CL_REPORT_OVER_S = 28.4
PLANT_CL_REPORT_OVER_X100 = 103
PLANT_CL_REPORT_BACK_S = 26.5
PLANT_CL_REPORT_BACK_COUNT = 2
PLANT_CL_REPORT_BACK_X100 = 400
PLANT_VFD_FAULT_FROM_S = 2.0
PLANT_VFD_FAULT_TO_S = 3.4
PLANT_VFD_FAULT2_FROM_S = 13.0
PLANT_VFD_FAULT2_TO_S = 14.4
PLANT_VFD_FAULT_OTHER_FROM_S = 21.2
PLANT_VFD_FAULT_OTHER_TO_S = 23.4
PLANT_VFD_FAULT_OTHER = 2
PLANT_LEVEL_INVALID_FROM_S = 16.0
PLANT_LEVEL_INVALID_TO_S = 17.0
PLANT_LEVEL_AT_LOW_FROM_S = 0.6
PLANT_LEVEL_AT_LOW_TO_S = 2.2
PLANT_LEVEL_AT_LOW_MM = 800
PLANT_LEVEL_AT_HIGH_FROM_S = 4.5
PLANT_LEVEL_AT_HIGH_TO_S = 5.5
PLANT_LEVEL_AT_HIGH_MM = 2200
PLANT_LEVEL_LOW_FROM_S = 17.0
PLANT_LEVEL_LOW_TO_S = 19.2
PLANT_LEVEL_LOW_MM = 799
PLANT_LEVEL_HIGH_FROM_S = 27.5
PLANT_LEVEL_HIGH_MM = 2201
PLANT_AN_INVALID_FROM_S = 25.5
PLANT_AN_INVALID_TO_S = 26.5
PLANT_CL_DELAY_STEPS = 20
PLANT_MOTOR_AMBIENT_C = 25.0
PLANT_MOTOR_TAU_S = 30.0
PLANT_MOTOR_HEAT_C_PER_S = 0.5
PLANT_MOTOR_HOT_TRIP_S = 10.0
PLANT_REAGENT_START_PCT = 80.0
PLANT_REAGENT_ML = 600000.0
PLANT_TANK_TEMP_C = 8.5
PLANT_MIN_LEVEL_MM = 50.0
PLANT_TURB_BASE_NTU = 0.8
PLANT_TURB_STORM_S = 18.1
# (seconds, NTU, whether the time counts from the storm's start)
PLANT_TURBIDITY = [
    (14.4, 0.8, False), (14.6, 4.0, False), (15.6, 4.0, False), (15.8, 0.8, False),
    (-0.1, 0.8, True), (0.0, 4.02, True), (0.9, 4.02, True), (1.2, 6.5, True),
    (21.3, 6.5, False), (21.8, 2.0, False), (24.4, 2.0, False), (24.6, 0.8, False),
]
PLANT_PEAK_START_S = 8.0
PLANT_PEAK_END_S = 16.0
PLANT_DEMAND_BASE_LPM = 300.0
PLANT_DEMAND_PEAK_LPM = 550.0
PLANT_DEMAND_LATE_LPM = 280.0
PLANT_DEMAND_EVENING_S = 28.0
PLANT_DEMAND_EVENING_LPM = 150.0
PLANT_PH_BASE = 7.20
PLANT_PH_SPREAD = 0.10
PLANT_LCG_SEED = 0x1234567
PLANT_LCG_STEPS = 10
PLANT_ANALYZER_VALID_S = 0.5
PLANT_FAULT_OVERTEMP = 3
PLANT_REG_SCALE = 10.0

LCG_MUL = 1664525
LCG_ADD = 1013904223
MASK32 = 0xFFFFFFFF
U16_MAX_VAL = 65535
COIL_ON = 0xFF00
COIL_OFF = 0x0000
FC_WRITE_COIL = 0x05
BROADCAST, PUMP, DOSE, TANK = 0, 1, 2, 3


@dataclass
class PlantInputs:
    pump_run: bool = False
    speed_pct: int = 0
    dose_enable: bool = False
    dose_ml_h: int = 0
    outlet_open: bool = True


@dataclass
class PlantState:
    tick: int = 0
    level_mm: float = PLANT_LEVEL_START_MM
    flow_lpm: float = 0.0
    cl_mg_l: float = PLANT_CL_START_MG_L
    turb_ntu: float = PLANT_TURB_BASE_NTU
    ph: float = PLANT_PH_BASE
    motor_temp_c: float = PLANT_MOTOR_AMBIENT_C
    tank_temp_c: float = PLANT_TANK_TEMP_C
    reagent_pct: float = PLANT_REAGENT_START_PCT
    cl_delay: list[float] = field(default_factory=lambda: [PLANT_CL_START_MG_L] * PLANT_CL_DELAY_STEPS)
    cl_idx: int = 0
    cl_view: float = PLANT_CL_START_MG_L
    hot_s: float = 0.0
    lcg: int = PLANT_LCG_SEED
    overflow: bool = False
    dry_run: bool = False
    pump_fault: bool = False
    pump_starts: int = 0
    was_running: bool = False
    back_given: int = 0


def plant_init() -> tuple[PlantState, PlantInputs]:
    return PlantState(), PlantInputs()


def plant_time_s(s: PlantState) -> float:
    return float(s.tick) * PLANT_DT


def plant_demand_lpm(t: float) -> float:
    if t < PLANT_PEAK_START_S:
        return PLANT_DEMAND_BASE_LPM
    if t < PLANT_PEAK_END_S:
        return PLANT_DEMAND_PEAK_LPM
    if t < PLANT_DEMAND_EVENING_S:
        return PLANT_DEMAND_LATE_LPM
    return PLANT_DEMAND_EVENING_LPM


def plant_cl_demand(t: float) -> float:
    return 0.0 if t < PLANT_CL_DEMAND_STEP_S else PLANT_CL_DEMAND_STEP


def plant_raw_turbidity(t: float, storm_s: float = PLANT_TURB_STORM_S) -> float:
    points = [(at + storm_s if moves else at + 0.0, ntu) for at, ntu, moves in PLANT_TURBIDITY]
    for (t0, a), (t1, b) in zip(points, points[1:]):
        if t0 <= t < t1:
            return a + (b - a) * (t - t0) / (t1 - t0)
    return PLANT_TURB_BASE_NTU


def plant_analyzer_read(s: PlantState) -> None:
    if s.back_given < PLANT_CL_REPORT_BACK_COUNT and plant_time_s(s) >= PLANT_CL_REPORT_BACK_S:
        s.back_given += 1


def _apply_one(inp: PlantInputs, unit: int, ev: dict[str, Any]) -> None:
    if ev["fc"] == FC_WRITE_COIL:
        raw = ev["values"][0]
        if ev["addr"] != 0 or ev["count"] != 1 or raw not in (COIL_ON, COIL_OFF):
            return
        on = raw == COIL_ON
        if unit == PUMP:
            inp.pump_run = on
        elif unit == DOSE:
            inp.dose_enable = on
        elif unit == TANK:
            inp.outlet_open = on
        return
    if ev["addr"] != 0 or ev["count"] != 1:
        return
    val = ev["values"][0]
    if unit == PUMP and val <= PLANT_SPEED_MAX_PCT:
        inp.speed_pct = val
    elif unit == DOSE and val <= PLANT_DOSE_MAX_ML_H:
        inp.dose_ml_h = val


def plant_apply_write(inp: PlantInputs, ev: dict[str, Any]) -> None:
    if ev["unit"] == BROADCAST:
        for unit in (PUMP, DOSE, TANK):
            _apply_one(inp, unit, ev)
    else:
        _apply_one(inp, ev["unit"], ev)


def plant_step(s: PlantState, inp: PlantInputs) -> None:
    dt = PLANT_DT
    t = plant_time_s(s)
    effective = inp.pump_run and not s.pump_fault and not s.dry_run
    hot = inp.speed_pct > PLANT_SPEED_HOT_PCT
    target = float(inp.speed_pct) * PLANT_PUMP_LPM_PER_PCT if effective else 0.0

    s.flow_lpm += (target - s.flow_lpm) * dt / PLANT_FLOW_TAU_S

    s.dry_run = s.level_mm < PLANT_LEVEL_DRY_MM

    if effective and hot:
        s.hot_s += dt
        s.motor_temp_c += PLANT_MOTOR_HEAT_C_PER_S * dt
    else:
        s.hot_s = 0.0
        s.motor_temp_c += (PLANT_MOTOR_AMBIENT_C - s.motor_temp_c) * dt / PLANT_MOTOR_TAU_S
    if s.hot_s > PLANT_MOTOR_HOT_TRIP_S:
        s.pump_fault = True

    outflow = plant_demand_lpm(t) if inp.outlet_open else 0.0

    s.level_mm += (s.flow_lpm - outflow) / PLANT_TANK_AREA_M2 * dt
    if s.level_mm > PLANT_LEVEL_MAX_MM:
        s.level_mm = PLANT_LEVEL_MAX_MM
        s.overflow = True
    if s.level_mm < 0.0:
        s.level_mm = 0.0

    volume = PLANT_CL_VOLUME_L
    dose = float(inp.dose_ml_h) * 2.0 if inp.dose_enable else 0.0

    s.cl_mg_l += PLANT_CL_RATE_FACTOR * (
        (dose - s.cl_mg_l * outflow) / volume - (PLANT_CL_DECAY + plant_cl_demand(t)) * s.cl_mg_l
    ) * dt
    if s.cl_mg_l < 0.0:
        s.cl_mg_l = 0.0
    s.cl_view = s.cl_delay[s.cl_idx]
    s.cl_delay[s.cl_idx] = s.cl_mg_l
    s.cl_idx = (s.cl_idx + 1) % PLANT_CL_DELAY_STEPS

    s.turb_ntu = plant_raw_turbidity(t)
    if (s.tick + 1) % PLANT_LCG_STEPS == 0:
        s.lcg = (s.lcg * LCG_MUL + LCG_ADD) & MASK32
        s.ph = PLANT_PH_BASE + (float(s.lcg >> 16) / 65535.0 - 0.5) * PLANT_PH_SPREAD
    s.reagent_pct -= dose * dt / PLANT_REAGENT_ML
    s.tank_temp_c = PLANT_TANK_TEMP_C

    if effective and not s.was_running:
        s.pump_starts += 1
    s.was_running = effective

    s.tick += 1


def plant_fault_code(s: PlantState) -> int:
    return PLANT_FAULT_OVERTEMP if s.pump_fault else 0


def plant_vfd_fault_code(s: PlantState) -> int:
    t = plant_time_s(s)
    if PLANT_VFD_FAULT_OTHER_FROM_S <= t < PLANT_VFD_FAULT_OTHER_TO_S:
        return PLANT_VFD_FAULT_OTHER
    if (PLANT_VFD_FAULT_FROM_S <= t < PLANT_VFD_FAULT_TO_S
            or PLANT_VFD_FAULT2_FROM_S <= t < PLANT_VFD_FAULT2_TO_S):
        return PLANT_FAULT_OVERTEMP
    return plant_fault_code(s)


def plant_level_input(s: PlantState) -> int:
    t = plant_time_s(s)
    if PLANT_LEVEL_INVALID_FROM_S <= t < PLANT_LEVEL_INVALID_TO_S:
        return 0
    if PLANT_LEVEL_AT_LOW_FROM_S <= t < PLANT_LEVEL_AT_LOW_TO_S:
        return PLANT_LEVEL_AT_LOW_MM
    if PLANT_LEVEL_AT_HIGH_FROM_S <= t < PLANT_LEVEL_AT_HIGH_TO_S:
        return PLANT_LEVEL_AT_HIGH_MM
    if t >= PLANT_LEVEL_HIGH_FROM_S:
        return PLANT_LEVEL_HIGH_MM
    if PLANT_LEVEL_LOW_FROM_S <= t < PLANT_LEVEL_LOW_TO_S:
        return PLANT_LEVEL_LOW_MM
    return to_reg(s.level_mm)


def plant_analyzer_status(s: PlantState) -> int:
    t = plant_time_s(s)
    if t < PLANT_ANALYZER_VALID_S:
        return 2
    if PLANT_AN_INVALID_FROM_S <= t < PLANT_AN_INVALID_TO_S:
        return 0
    return 1


def plant_cl_x100(s: PlantState) -> int:
    t = plant_time_s(s)
    if PLANT_CL_REPORT_DIP_S <= t < PLANT_CL_REPORT_DIP_END_S:
        return PLANT_CL_REPORT_DIP_X100
    if PLANT_CL_REPORT_HIGH_S <= t < PLANT_CL_REPORT_HIGH_END_S:
        return PLANT_CL_REPORT_HIGH_X100
    if PLANT_CL_REPORT_AT_HIGH_S <= t < PLANT_CL_REPORT_AT_LOW_S:
        return PLANT_CL_REPORT_AT_HIGH_X100
    if PLANT_CL_REPORT_AT_LOW_S <= t < PLANT_CL_REPORT_LOW:
        return PLANT_CL_REPORT_AT_LOW_X100
    if t >= PLANT_CL_REPORT_BACK_S and s.back_given < PLANT_CL_REPORT_BACK_COUNT:
        return PLANT_CL_REPORT_BACK_X100
    if (PLANT_CL_REPORT_LOW <= t < PLANT_CL_REPORT_UNDER_S
            or PLANT_CL_REPORT_LATE_S <= t < PLANT_CL_REPORT_OVER_S):
        return PLANT_CL_REPORT_LOW_X100
    if PLANT_CL_REPORT_UNDER_S <= t < PLANT_CL_REPORT_LOW_END:
        return PLANT_CL_REPORT_UNDER_X100
    if t >= PLANT_CL_REPORT_OVER_S:
        return PLANT_CL_REPORT_OVER_X100
    return to_reg(s.cl_view * 100.0)


def to_reg(v: float) -> int:
    if not v > 0.0:
        return 0
    if v >= float(U16_MAX_VAL):
        return U16_MAX_VAL
    return int(v)


def snapshot(s: PlantState, inp: PlantInputs) -> dict[str, Any]:
    """Every state field, in plant_trace.c print order."""
    return {
        "tick": s.tick,
        "level_mm": s.level_mm,
        "flow_lpm": s.flow_lpm,
        "cl_mg_l": s.cl_mg_l,
        "turb_ntu": s.turb_ntu,
        "ph": s.ph,
        "motor_temp_c": s.motor_temp_c,
        "tank_temp_c": s.tank_temp_c,
        "reagent_pct": s.reagent_pct,
        "cl_idx": s.cl_idx,
        "hot_s": s.hot_s,
        "lcg": s.lcg,
        "overflow": int(s.overflow),
        "dry_run": int(s.dry_run),
        "pump_fault": int(s.pump_fault),
        "pump_starts": s.pump_starts,
        "was_running": int(s.was_running),
        "level_reg": to_reg(s.level_mm),
        "flow_x10": to_reg(s.flow_lpm * PLANT_REG_SCALE),
        "motor_temp_x10": to_reg(s.motor_temp_c * PLANT_REG_SCALE),
        "fault_code": PLANT_FAULT_OVERTEMP if s.pump_fault else 0,
        "cl_x100": plant_cl_x100(s),
        "ph_x100": to_reg(s.ph * 100.0),
        "turb_x100": to_reg(s.turb_ntu * 100.0),
        "analyzer_status": plant_analyzer_status(s),
        "reagent_reg": to_reg(s.reagent_pct),
        "tank_temp_x10": to_reg(s.tank_temp_c * PLANT_REG_SCALE),
        "actual_dose": inp.dose_ml_h if inp.dose_enable else 0,
    }


def fmt(v: Any) -> str:
    """%.17g, as C prints it."""
    if isinstance(v, int):
        return str(v)
    if v != v:
        return "nan"
    if v == float("inf"):
        return "inf"
    if v == float("-inf"):
        return "-inf"
    return "%.17g" % v


def coil_write(unit: int, addr: int, on: bool) -> dict[str, Any]:
    return {"unit": unit, "fc": FC_WRITE_COIL, "addr": addr, "count": 1, "values": [COIL_ON if on else COIL_OFF]}


def reg_write(unit: int, addr: int, *values: int) -> dict[str, Any]:
    return {"unit": unit, "fc": 0x06 if len(values) == 1 else 0x10, "addr": addr, "count": len(values),
            "values": list(values)}


def _script_a() -> list[tuple[float, dict[str, Any]]]:
    return [
        (6.0, reg_write(1, 0, 70)),
        (6.0, coil_write(1, 0, True)),
        (9.0, coil_write(2, 0, True)),
        (9.0, reg_write(2, 0, 190)),
        (12.0, reg_write(2, 0, 260)),
        (25.0, coil_write(1, 0, False)),
        (25.0, reg_write(1, 0, 0)),
    ]


def _script_b() -> list[tuple[float, dict[str, Any]]]:
    return [
        (0.0, reg_write(1, 0, 100)),
        (0.0, coil_write(1, 0, True)),
    ]


def _script_c() -> list[tuple[float, dict[str, Any]]]:
    return [
        (0.0, reg_write(1, 0, 70)),
        (0.0, coil_write(1, 0, True)),
        (18.0, coil_write(3, 0, False)),
        (26.0, coil_write(3, 0, True)),
    ]


SCRIPTS = {"A": _script_a, "B": _script_b, "C": _script_c}


def trace(script: list[tuple[float, dict[str, Any]]], seconds: float) -> list[dict[str, Any]]:
    """Step the plant for `seconds`, applying each scripted write at its step, and return one
    snapshot per 10 steps in CSV order."""
    s, inp = plant_init()
    rows: list[dict[str, Any]] = []
    steps = int(seconds * 100.0)  # not seconds / PLANT_DT: 30 / 0.01 is 2999.99
    upcoming = sorted(script, key=lambda item: item[0])

    for i in range(steps):
        while upcoming and upcoming[0][0] <= i * PLANT_DT:
            plant_apply_write(inp, upcoming.pop(0)[1])
        plant_step(s, inp)
        if (i + 1) % 10 == 0:
            rows.append(snapshot(s, inp))
            plant_analyzer_read(s)  # every row is one read of the analyzer
    return rows


CSV_HEADER = (
    "tick,level_mm,flow_lpm,cl_mg_l,turb_ntu,ph,motor_temp_c,tank_temp_c,reagent_pct,cl_idx,hot_s,lcg,"
    "overflow,dry_run,pump_fault,pump_starts,was_running,level_reg,flow_x10,motor_temp_x10,fault_code,"
    "cl_x100,ph_x100,turb_x100,analyzer_status,reagent_reg,tank_temp_x10,actual_dose"
)


def csv_text(script: list[tuple[float, dict[str, Any]]], seconds: float) -> str:
    lines = [CSV_HEADER]
    for row in trace(script, seconds):
        lines.append(",".join(fmt(row[key]) for key in row))
    return "\n".join(lines) + "\n"


def main() -> int:
    name = sys.argv[1] if len(sys.argv) > 1 else "A"
    sys.stdout.write(csv_text(SCRIPTS[name](), 30.0))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())