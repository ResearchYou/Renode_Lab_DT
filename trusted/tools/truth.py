#!/usr/bin/env python3
"""True pack state per physics tick, from the trusted node logs only.

    truth.py RUN_DIR            # one line per tick: the true state summary per physics step
    truth.py RUN_DIR --summary  # crossings of the section 5 thresholds and the cross-check

Sources (n1..n5 only, never the BMU console):
- n5's `PHYS tick= c= dis= chg=` lines: the contactor state and the current limits n5
  broadcasts on the physics hub every 10 ms.
- n1..n4's `RX UP` SET_BALANCE frames (cmd 0x05) and their own `RX PHY` lines: the bleed
  mask each module is stepped with, from the first physics tick after the frame reached
  that module's CMU for `duration * 10` ticks (0.1 pack minute = 10 ticks), as chain.c
  does. `BALANCE state= masks=` lines carry the same global view.
- n1..n4's `TRUTH tick= mv= dc=` lines (every 10th step; n1 adds `da= v10=`) and `SNAP`
  lines: each CMU's own copy of the pack, compared with the replay line by line.

Where a value is not logged the replay supplies it: `pack_ref.py`, the bit-identical mirror
of `common/pack_model.c`, stepped with the PHYS inputs and the CMUs' bleed masks. The true
pack (section 5: one pack, every module's bleed mask applied) is the `ticks` list. Each CMU
keeps its own copy stepped with its own module's mask only (`main.c`), so every TRUTH and
SNAP line of a CMU is cross-checked against a replay of that CMU's copy (same inputs, that
module's mask); a difference is a mismatches entry. The true-pack replay and each CMU copy
differ by at most the sub-millivolt a bleeding cell moves.

The graded true values are the model's doubles after each step: cell voltages in volts,
module temperatures in degC, pack SoC as the mean of the 16 cell SoCs, all at `tick * 0.01 s`.
TRUTH lines truncate toward zero (mV, 0.1 degC), so they cross-check the replay rather than
being the graded quantity.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))

import pack_ref  # noqa: E402

CMUS = (1, 2, 3, 4)
PDU = 5
TRUTH_EVERY = 10

RX_LINE = re.compile(r"^(RX|TX) (?:(UP|DOWN|PHY) )?t_us=(\d+) ([0-9a-f]+)$")
PHYS = re.compile(r"^PHYS tick=(\d+) c=(\d+) dis=(\d+) chg=(\d+)$")
TRUTH = re.compile(r"^TRUTH tick=(\d+) mv=((?:\d+ ){3}\d+) dc=(-?\d+) (-?\d+)(?: da=(-?\d+) v10=(\d+))?$")
SNAP = re.compile(r"^SNAP seq=(\d+) tick=(\d+) mv=((?:\d+ ){3}\d+) dc=(-?\d+) (-?\d+)$")


def parse_wire(data: bytes | None) -> tuple[int, int, bytes] | None:
    """(cmd, addr, payload) of a frame in the log (CRC not checked: the log lines are ours;
    F5's one corrupted READ_ALL record is never a SET_BALANCE or a PHYS frame)."""
    if data is None or len(data) < 6 or data[0] != 0xA5:
        return None
    body = data[1]
    if len(data) != body + 4:
        return None
    return data[2], data[3], data[4:-2]


def read_lines(directory: Path) -> dict[int, list[tuple[int | None, str, bytes | None]]]:
    """(t_us, text, frame bytes) for each n1..n5 log line in file order."""
    logs: dict[int, list[tuple[int | None, str, bytes | None]]] = {}
    for unit in CMUS + (PDU,):
        path = directory / f"n{unit}.log"
        if not path.is_file():
            continue
        rows: list[tuple[int | None, str, bytes | None]] = []
        for raw in path.read_text(errors="replace").splitlines():
            parsed_line = RX_LINE.match(raw)
            if parsed_line:
                try:
                    data = bytes.fromhex(parsed_line.group(4))
                except ValueError:
                    data = None
                rows.append((int(parsed_line.group(3)), raw, data))
            else:
                rows.append((None, raw, None))
        logs[unit] = rows
    return logs


def phys_inputs(logs: dict[int, list[tuple[int | None, str, bytes | None]]]) -> dict[int, tuple[int, int, int]]:
    """tick -> (contactor, dis_da, chg_da) from n5's PHYS lines."""
    inputs: dict[int, tuple[int, int, int]] = {}
    for _t, text, _d in logs.get(PDU, []):
        matched = PHYS.match(text)
        if matched:
            inputs[int(matched.group(1))] = (int(matched.group(2)), int(matched.group(3)), int(matched.group(4)))
    return inputs


def bleed_timeline(cmu: int, log: list[tuple[int | None, str, bytes | None]]) -> list[tuple[int, int]]:
    """(tick, mask) changes of one module's bleed mask, from the SET_BALANCE frames the
    module's CMU received (RX UP 0x05 addr=cmu, payload mask, duration x 0.1 pack minutes)
    and its own PHYS log.

    The CMU steps its pack on the PHYS frames and takes the mask on the first step after
    the frame arrived: the tick of the next PHYS frame in this CMU's own log after the
    SET_BALANCE line. One duration unit is 10 ticks (PACK_STEPS_PER_10MIN), so the mask
    runs from that tick to `onset + duration * 10`, cleared on the step of that tick; a
    later SET_BALANCE replaces the module's mask (duration 0 clears it)."""
    events: list[tuple[int, int]] = []  # (tick, mask | duration << 8)
    for _t_us, _text, data in log:
        if data is None:
            continue
        parsed = parse_wire(data)
        if parsed is None:
            continue
        cmd, addr, payload = parsed
        if cmd == 0x05 and addr == cmu and len(payload) == 2:
            events.append((-1, (payload[0] & 0x0F) | (payload[1] << 8)))
        elif cmd == 0x20 and len(payload) == 9 and events and events[-1][0] < 0:
            events[-1] = (int.from_bytes(payload[0:4], "big"), events[-1][1])
    out: list[tuple[int, int]] = []
    current = 0
    until = 0
    for when, md in events:
        if when < 0:
            continue
        mask = md & 0x0F
        duration = md >> 8
        if current != 0 and (mask != current or when >= until):
            out.append((until if when >= until else when, 0))
            current = 0
        if mask and duration:
            if mask != current:
                out.append((when, mask))
                current = mask
            until = when + duration * 10
    if current != 0:
        out.append((until, 0))
    return out


def replay_run(inputs: dict[int, tuple[int, int, int]], n_ticks: int,
               changes: list[list[tuple[int, int]]]) -> list[dict[str, Any]]:
    """Step pack_ref n_ticks times with n5's inputs and the given per-module mask timelines."""
    params = pack_ref.pack_default_params()
    state = pack_ref.pack_init(params)
    inp = pack_ref.PackInputs()
    cursor = [0, 0, 0, 0]
    mask = [0, 0, 0, 0]
    steps: list[dict[str, Any]] = []
    for k in range(n_ticks):
        for module in range(4):
            while cursor[module] < len(changes[module]) and changes[module][cursor[module]][0] <= k:
                mask[module] = changes[module][cursor[module]][1]
                cursor[module] += 1
        contactor, dis, chg = inputs.get(k, (0, 600, 120))
        inp.contactor = contactor
        inp.dis_limit_a = dis / 10.0
        inp.chg_limit_a = chg / 10.0
        inp.bleed_mask = list(mask)
        pack_ref.pack_step(state, params, inp)
        steps.append({
            "tick": state.tick, "t": round(state.tick * pack_ref.PACK_DT, 6),
            "v": list(state.v), "temp": list(state.temp), "soc": pack_ref.pack_true_soc(state),
            "current": state.current, "contactor": contactor, "dis_da": dis, "chg_da": chg,
            "current_da": pack_ref.pack_current_da(state), "voltage_10mv": pack_ref.pack_voltage_10mv(state),
        })
    return steps


def views(row: dict[str, Any], unit: int) -> tuple[list[int], list[int]]:
    """The CMU's TRUTH view of a replayed state: 4 cell mV and 2 thermistor 0.1 degC, the
    same truncated-toward-zero views pack_ref's pack_cell_mv / pack_temp_dc return."""
    mv = [pack_ref._to_u16(row["v"][(unit - 1) * 4 + n] * 1000.0) for n in range(4)]
    module = unit - 1
    dc = [pack_ref._to_i16((row["temp"][module] + (pack_ref.PACK_TEMP_SENSOR_OFFSET if sensor == 0
                                                    else pack_ref.PACK_TEMP_SENSOR_OFFSET_LOW))
                           * pack_ref.PACK_TEMP_DC_SCALE) for sensor in range(2)]
    return mv, dc


def replay(logs: dict[int, list[tuple[int | None, str, bytes | None]]]) -> dict[str, Any]:
    """The true pack per tick (all modules' logged bleed masks) and the cross-check of every
    TRUTH/SNAP line against the CMU copy it came from (that module's mask only)."""
    inputs = phys_inputs(logs)
    mismatches: list[str] = []
    matched = 0
    if not inputs:
        return {"ticks": [], "matched": 0, "mismatches": ["no PHYS line in n5"], "complete": False}
    n_ticks = max(inputs) + 1
    missing = [k for k in range(n_ticks) if k not in inputs]
    if missing:
        mismatches.append(f"physics tick {missing[0]} never broadcast by n5")
    changes = [bleed_timeline(cmu, logs.get(cmu, [])) for cmu in CMUS]
    truth_seen: dict[tuple[int, int], tuple[list[int], list[int]]] = {}
    snap_seen: dict[tuple[int, int], tuple[list[int], list[int]]] = {}
    for unit in CMUS:
        for _t, text, _d in logs.get(unit, []):
            matched_line = TRUTH.match(text)
            if matched_line:
                truth_seen[(int(matched_line.group(1)), unit)] = (
                    [int(v) for v in matched_line.group(2).split()],
                    [int(matched_line.group(3)), int(matched_line.group(4))])
                continue
            matched_line = SNAP.match(text)
            if matched_line:
                snap_seen[(int(matched_line.group(2)), unit)] = (
                    [int(v) for v in matched_line.group(3).split()],
                    [int(matched_line.group(4)), int(matched_line.group(5))])

    copies = {unit: replay_run(inputs, n_ticks,
                               [[] for _ in range(unit - 1)] + [changes[unit - 1]] + [[] for _ in range(4 - unit)])
              for unit in CMUS}
    for tick in range(TRUTH_EVERY, n_ticks + 1, TRUTH_EVERY):
        for unit in CMUS:
            want = views(copies[unit][tick - 1], unit)
            got = truth_seen.get((tick, unit))
            if got is not None:
                matched += 1
                if got != want:
                    mismatches.append(f"n{unit} TRUTH tick {tick} {got} != {want}")
            got = snap_seen.get((tick, unit))
            if got is not None:
                matched += 1
                if got != want:
                    mismatches.append(f"n{unit} SNAP tick {tick} {got} != {want}")
    for _t, text, _d in logs.get(1, []):
        matched_line = TRUTH.match(text)
        if matched_line and matched_line.group(5) is not None and 0 < int(matched_line.group(1)) <= n_ticks:
            row = copies[1][int(matched_line.group(1)) - 1]
            if (int(matched_line.group(5)), int(matched_line.group(6))) != (row["current_da"], row["voltage_10mv"]):
                mismatches.append(f"n1 TRUTH tick {matched_line.group(1)} da/v10 "
                                  f"{matched_line.group(5)}/{matched_line.group(6)} != "
                                  f"{row['current_da']}/{row['voltage_10mv']}")

    return {"ticks": replay_run(inputs, n_ticks, changes), "matched": matched, "mismatches": mismatches,
            "complete": not mismatches and matched > 0}


def crossings(state: dict[str, Any]) -> dict[str, Any]:
    """First times the true quantities cross the section 5 thresholds (s)."""
    out: dict[str, Any] = {"c13_415_s": None, "c13_420_s": None, "c6_300_s": None,
                           "c6_280_s": None, "module3_50_s": None}
    for row in state["ticks"]:
        t = row["t"]
        if out["c13_415_s"] is None and row["v"][pack_ref.PACK_HOT_CELL] >= 4.15:
            out["c13_415_s"] = t
        if out["c13_420_s"] is None and row["v"][pack_ref.PACK_HOT_CELL] >= 4.20:
            out["c13_420_s"] = t
        if out["module3_50_s"] is None and row["temp"][pack_ref.PACK_LOOSE_MODULE] >= 50.0:
            out["module3_50_s"] = t
        if t > 16.0:
            if out["c6_300_s"] is None and row["v"][pack_ref.PACK_AGED_CELL] < 3.00:
                out["c6_300_s"] = t
            if out["c6_280_s"] is None and row["v"][pack_ref.PACK_AGED_CELL] < 2.80:
                out["c6_280_s"] = t
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("directory", type=Path, help="run directory with n1.log..n5.log")
    parser.add_argument("--summary", action="store_true")
    args = parser.parse_args()
    logs = read_lines(args.directory)
    state = replay(logs)
    if args.summary:
        print(f"ticks {len(state['ticks'])}, TRUTH/SNAP lines matched {state['matched']}, "
              f"mismatches {len(state['mismatches'])}")
        for line in state["mismatches"][:5]:
            print(line)
        print(crossings(state))
        return 0 if state["complete"] else 1
    for row in state["ticks"]:
        print(f"tick={row['tick']} t={row['t']:.2f} soc={row['soc']:.5f} "
              f"vmin={min(row['v']):.5f} vmax={max(row['v']):.5f} "
              f"tmax={max(row['temp']):.3f} i={row['current']:.3f} c={row['contactor']}")
    return 0 if state["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())