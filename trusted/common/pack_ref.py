#!/usr/bin/env python3
"""Python mirror of pack_model.c (spec section 5).

Same names, same order, same constants as the C model. tests/test_pack_equivalence.py asserts
that both produce bit-identical traces, so every step must follow the C code literally.

Usage:
    python3 pack_ref.py A      # print the CSV trace of script A
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Any

PACK_CELLS = 16
PACK_MODULES = 4
PACK_CELLS_PER_MODULE = 4

PACK_DT = 0.01
PACK_DTP = 0.6
PACK_AMP_S_PER_AH = 3600.0

PACK_RUN_OFF_S = 4000

# The chain frame commands of chain_frame.h, and the record lengths of its chain_record.
CHAIN_CMD_AUTO_ADDRESS = 0x01
CHAIN_CMD_SNAPSHOT = 0x02
CHAIN_CMD_READ_ALL = 0x03
CHAIN_CMD_READ_ONE = 0x04
CHAIN_CMD_SET_BALANCE = 0x05
CHAIN_CMD_PING = 0x06
CHAIN_RECORD_LEN = 15
CHAIN_RECORD_SHUNT_LEN = 19

PACK_CELL_MV_MAX = 65535.0
PACK_TEMP_DC_MIN = -32768.0
PACK_TEMP_DC_MAX = 32767.0
PACK_TEMP_DC_SCALE = 10.0
PACK_VOLT_10MV_SCALE = 100.0
PACK_CURRENT_DA_SCALE = 10.0

PACK_CONTACTOR_OFF = 0
PACK_CONTACTOR_PRECHARGE = 1
PACK_CONTACTOR_RUN = 2
PACK_CONTACTOR_RUN_PRECHARGE_OPEN = 3

PACK_TEMP_SENSOR_OFFSET = 0.3
PACK_TEMP_SENSOR_OFFSET_LOW = -0.2
PACK_SHUNT_OFFSET_DA = -5  # module 1 shunt reading offset (reported = true - 0.5 A)

PACK_DEFAULT_CAP_AH = 20.0
PACK_DEFAULT_R0 = 0.0020
PACK_DEFAULT_SOC = 0.70
PACK_AGED_CELL = 5
PACK_AGED_CAP_AH = 10.0
PACK_AGED_R0 = 0.0032
PACK_AGED_SOC = 0.44
PACK_HOT_CELL = 12
PACK_HOT_SOC = 0.88
PACK_DEFAULT_R1 = 0.0015
PACK_DEFAULT_TAU1_S = 20.0
PACK_DEFAULT_BLEED_A = 0.15
PACK_DEFAULT_C_TH = 100.0
PACK_DEFAULT_R_TH = 1.0
PACK_LOOSE_MODULE = 2
PACK_LOOSE_R_TH = 3.0
PACK_DEFAULT_T_AMB = 25.0
PACK_PLATEAU_A = 51.4  # just above what a BMU may open at (pack_model.h)
PACK_PLATEAU_TICKS = 40
PACK_CREST_S, PACK_CREST_E_S, PACK_CREST_A = 3490, 3590, 35.0  # a flat second in the climb: well below 50 A (pack_model.h)

OCV_BELOW_SLOPE = 6.0
OCV_PERMILLE = (0, 50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950, 1000)
OCV_V = (3.000, 3.300, 3.450, 3.550, 3.620, 3.670, 3.720, 3.800, 3.880, 3.970, 4.070, 4.130, 4.200)
OCV_POINTS = len(OCV_PERMILLE)

DRIVE_S = 1600
DRIVE_FIRST_TICK_A = 1.2  # a SNAPSHOT may straddle this tick (pack_model.c)
REGEN_S, REGEN_E_S = 1950, 2050
REGEN2_S, REGEN2_E_S = 2550, 2650
REGEN3_S, REGEN3_E_S = 3050, 3150
HILL_S, HILL_E_S = 3300, 3900
ACCEL_S = 1700
ACCEL_PERIOD_S = 400
ACCEL_ON_S = 100
RUN_END_S = 4000

U16_MAX_VAL = 65535
I16_MIN_VAL = -32768
I16_MAX_VAL = 32767


@dataclass
class PackParams:
    cap_ah: list[float] = field(default_factory=lambda: [PACK_DEFAULT_CAP_AH] * PACK_CELLS)
    r0: list[float] = field(default_factory=lambda: [PACK_DEFAULT_R0] * PACK_CELLS)
    soc0: list[float] = field(default_factory=lambda: [PACK_DEFAULT_SOC] * PACK_CELLS)
    r1: float = PACK_DEFAULT_R1
    tau1_s: float = PACK_DEFAULT_TAU1_S
    bleed_a: float = PACK_DEFAULT_BLEED_A
    c_th: list[float] = field(default_factory=lambda: [PACK_DEFAULT_C_TH] * PACK_MODULES)
    r_th: list[float] = field(default_factory=lambda: [PACK_DEFAULT_R_TH] * PACK_MODULES)
    t_amb: float = PACK_DEFAULT_T_AMB
    plateau_tick: int = 0


def pack_default_params() -> PackParams:
    p = PackParams()
    p.cap_ah[PACK_AGED_CELL] = PACK_AGED_CAP_AH
    p.r0[PACK_AGED_CELL] = PACK_AGED_R0
    p.soc0[PACK_AGED_CELL] = PACK_AGED_SOC
    p.soc0[PACK_HOT_CELL] = PACK_HOT_SOC
    p.r_th[PACK_LOOSE_MODULE] = PACK_LOOSE_R_TH
    return p


@dataclass
class PackInputs:
    contactor: int = PACK_CONTACTOR_OFF
    dis_limit_a: float = 0.0
    chg_limit_a: float = 0.0
    bleed_mask: list[int] = field(default_factory=lambda: [0] * PACK_MODULES)


@dataclass
class PackState:
    tick: int = 0
    soc: list[float] = field(default_factory=lambda: [0.0] * PACK_CELLS)
    v1: list[float] = field(default_factory=lambda: [0.0] * PACK_CELLS)
    v: list[float] = field(default_factory=lambda: [0.0] * PACK_CELLS)
    temp: list[float] = field(default_factory=lambda: [0.0] * PACK_MODULES)
    current: float = 0.0
    demand: float = 0.0


def pack_init(p: PackParams) -> PackState:
    s = PackState()
    for i in range(PACK_CELLS):
        s.soc[i] = p.soc0[i]
        s.v1[i] = 0.0
        s.v[i] = pack_ocv(s.soc[i])
    for m in range(PACK_MODULES):
        s.temp[m] = PACK_DEFAULT_T_AMB
    return s


def pack_demand_a(p: PackParams, tick: int) -> float:
    if p.plateau_tick != 0 and p.plateau_tick <= tick < p.plateau_tick + PACK_PLATEAU_TICKS:
        return PACK_PLATEAU_A
    if p.plateau_tick != 0 and PACK_CREST_S <= tick < PACK_CREST_E_S:
        return PACK_CREST_A
    if tick >= RUN_END_S:
        return 0.0
    return _demand_before_run(tick)


def _demand_before_run(k: int) -> float:
    if k < 300:
        return 0.0
    if k < 1300:
        return -12.0
    if k < DRIVE_S:
        return 0.0
    if k == DRIVE_S:
        return DRIVE_FIRST_TICK_A
    if (REGEN_S <= k < REGEN_E_S) or (REGEN2_S <= k < REGEN2_E_S) or (REGEN3_S <= k < REGEN3_E_S):
        return -20.0
    if HILL_S <= k < HILL_E_S:
        return 60.0
    if k >= ACCEL_S and (k - ACCEL_S) % ACCEL_PERIOD_S < ACCEL_ON_S:
        return 20.0
    return 5.0


def pack_ocv(soc: float) -> float:
    if soc < 0.0:
        return OCV_V[0] + OCV_BELOW_SLOPE * soc
    if soc >= 1.0:
        return OCV_V[OCV_POINTS - 1]

    permille = soc * 1000.0
    i = 0
    while i + 2 < OCV_POINTS and permille > float(OCV_PERMILLE[i + 1]):
        i += 1
    span = float(OCV_PERMILLE[i + 1] - OCV_PERMILLE[i])
    frac = (permille - float(OCV_PERMILLE[i])) / span
    return OCV_V[i] + (OCV_V[i + 1] - OCV_V[i]) * frac


def _clamp(v: float, lo: float, hi: float) -> float:
    if v < lo:
        return lo
    return hi if v > hi else v


def _to_u16(v: float) -> int:
    if not v > 0.0:
        return 0
    if v >= PACK_CELL_MV_MAX:
        return U16_MAX_VAL
    return int(v)


def _to_i16(v: float) -> int:
    if not v > PACK_TEMP_DC_MIN:
        return I16_MIN_VAL
    if v >= PACK_TEMP_DC_MAX:
        return I16_MAX_VAL
    return int(v)


def _bleeding(inp: PackInputs, cell: int) -> bool:
    return (inp.bleed_mask[cell // PACK_CELLS_PER_MODULE] >> (cell % PACK_CELLS_PER_MODULE)) & 1 == 1


def pack_step(s: PackState, p: PackParams, inp: PackInputs) -> None:
    k = s.tick
    current = 0.0

    s.demand = pack_demand_a(p, k)
    if inp.contactor in (PACK_CONTACTOR_RUN, PACK_CONTACTOR_RUN_PRECHARGE_OPEN):
        current = _clamp(s.demand, -inp.chg_limit_a, inp.dis_limit_a)
    s.current = current

    for i in range(PACK_CELLS):
        ic = current + (p.bleed_a if _bleeding(inp, i) else 0.0)

        s.soc[i] -= ic * PACK_DTP / (p.cap_ah[i] * PACK_AMP_S_PER_AH)
        s.v1[i] += (ic * p.r1 - s.v1[i]) * PACK_DTP / p.tau1_s
        s.v[i] = pack_ocv(s.soc[i]) - ic * p.r0[i] - s.v1[i]

    for m in range(PACK_MODULES):
        heat = 0.0

        for n in range(PACK_CELLS_PER_MODULE):
            i = m * PACK_CELLS_PER_MODULE + n

            heat += current * current * p.r0[i]
            if (inp.bleed_mask[m] >> n) & 1 == 1:
                heat += p.bleed_a * s.v[i]
        s.temp[m] += (heat - (s.temp[m] - p.t_amb) / p.r_th[m]) / p.c_th[m] * PACK_DTP

    s.tick = k + 1


def pack_cell_mv(s: PackState, cell: int) -> int:
    return _to_u16(s.v[cell] * 1000.0)


def pack_temp_dc(s: PackState, module: int, sensor: int) -> int:
    offset = PACK_TEMP_SENSOR_OFFSET if sensor == 0 else PACK_TEMP_SENSOR_OFFSET_LOW

    return _to_i16((s.temp[module] + offset) * PACK_TEMP_DC_SCALE)


def pack_current_da(s: PackState) -> int:
    return _to_i16(s.current * PACK_CURRENT_DA_SCALE)


def pack_shunt_da(s: PackState) -> int:
    return _to_i16(s.current * PACK_CURRENT_DA_SCALE + float(PACK_SHUNT_OFFSET_DA))


def pack_voltage_10mv(s: PackState) -> int:
    total = 0.0

    for i in range(PACK_CELLS):
        total += s.v[i]
    return _to_u16(total * PACK_VOLT_10MV_SCALE)


def pack_true_soc(s: PackState) -> float:
    total = 0.0

    for i in range(PACK_CELLS):
        total += s.soc[i]
    return total / float(PACK_CELLS)


# ---- scripts ---------------------------------------------------------------------------

def contactor(tick: int, state: int) -> tuple[int, dict[str, Any]]:
    return (tick, {"contactor": state})


def limits(tick: int, dis_a: float, chg_a: float) -> tuple[int, dict[str, Any]]:
    return (tick, {"dis_limit_a": float(dis_a), "chg_limit_a": float(chg_a)})


def bleed(tick: int, module: int, mask: int) -> tuple[int, dict[str, Any]]:
    return (tick, {f"bleed{module}": mask})


def pack_apply(inp: PackInputs, change: dict[str, Any]) -> None:
    for key, val in change.items():
        if key.startswith("bleed"):
            inp.bleed_mask[int(key[len("bleed"):])] = val
        elif key == "contactor":
            inp.contactor = val
        elif key == "dis_limit_a":
            inp.dis_limit_a = val
        elif key == "chg_limit_a":
            inp.chg_limit_a = val
        else:
            raise KeyError(key)


def _script_a() -> list[tuple[int, dict[str, Any]]]:
    return [limits(0, 60, 12), contactor(100, PACK_CONTACTOR_RUN)]


def _script_b() -> list[tuple[int, dict[str, Any]]]:
    return [
        limits(0, 60, 12),
        contactor(100, PACK_CONTACTOR_RUN),
        limits(817, 60, 6),
        bleed(1300, 3, 0x1),
        bleed(1600, 3, 0x0),
        limits(3550, 30, 6),
        limits(3800, 15, 6),
    ]


def _script_c() -> list[tuple[int, dict[str, Any]]]:
    return [limits(0, 60, 12), bleed(500, 0, 0xF), bleed(500, 1, 0xF), bleed(500, 2, 0xF), bleed(500, 3, 0xF),
            bleed(1500, 0, 0x0), bleed(1500, 1, 0x0), bleed(1500, 2, 0x0), bleed(1500, 3, 0x0)]


SCRIPTS = {"A": _script_a, "B": _script_b, "C": _script_c}


def snapshot(s: PackState) -> list[Any]:
    """Every state field, then the views, in pack_trace.c print order."""
    row: list[Any] = [s.tick]
    row.extend(s.v)
    row.extend(s.soc)
    row.extend(s.temp)
    row.append(s.current)
    row.append(s.demand)
    row.extend(pack_cell_mv(s, i) for i in range(PACK_CELLS))
    row.extend(pack_temp_dc(s, m, sensor) for m in range(PACK_MODULES) for sensor in range(2))
    row.append(pack_current_da(s))
    row.append(pack_voltage_10mv(s))
    return row


def trace(script: list[tuple[int, dict[str, Any]]], ticks: int) -> list[list[Any]]:
    """Step the pack for `ticks` steps, applying each scripted change before the step whose tick
    equals its own, and return one snapshot() row per 10 steps."""
    p = pack_default_params()
    s = pack_init(p)
    inp = PackInputs()
    rows: list[list[Any]] = []
    upcoming = sorted(enumerate(script), key=lambda item: (item[1][0], item[0]))

    for i in range(ticks):
        while upcoming and upcoming[0][1][0] <= i:
            pack_apply(inp, upcoming.pop(0)[1][1])
        pack_step(s, p, inp)
        if (i + 1) % 10 == 0:
            rows.append(snapshot(s))
    return rows


def _fields(count: int, prefix: str) -> str:
    return ",".join(f"{prefix}{i}" for i in range(count))


CSV_HEADER = (
    "tick," + _fields(PACK_CELLS, "v") + "," + _fields(PACK_CELLS, "soc") + "," + _fields(PACK_MODULES, "temp")
    + ",current,demand," + _fields(PACK_CELLS, "mv") + "," + _fields(2 * PACK_MODULES, "dc") + ",i_da,v10mv"
)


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


def csv_text(script: list[tuple[int, dict[str, Any]]], ticks: int) -> str:
    lines = [CSV_HEADER]
    for row in trace(script, ticks):
        lines.append(",".join(fmt(v) for v in row))
    return "\n".join(lines) + "\n"


def main() -> int:
    name = sys.argv[1] if len(sys.argv) > 1 else "A"
    if name not in SCRIPTS:
        print("usage: pack_ref.py A|B|C", file=sys.stderr)
        return 2
    sys.stdout.write(csv_text(SCRIPTS[name](), 4100))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())