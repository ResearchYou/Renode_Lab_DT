#!/usr/bin/env python3
"""True pack state per physics tick, from the trusted node logs only.

    truth.py RUN_DIR            # one line per tick: the true state summary per physics step
    truth.py RUN_DIR --summary  # crossings of the section 5 thresholds and the cross-check

Sources (n1..n5 only, never the BMU console):
- n5's `APPLY tick= c= dis= chg= i=` lines (or the older `PHYS tick= c= dis= chg=` lines):
  the contactor state, current limits and applied true current of each physics step.
- n1..n4's `BLEED tick= mask= until=` lines: the bleed mask each module actually stepped
  with on that physics tick, written by the CMU itself when the mask or its timer changes.
  Older logs without `BLEED` lines fall back to the SET_BALANCE frames (`RX UP` cmd 0x05)
  and the tick of the next `RX PHY` line in that CMU's log.
- n1..n4's `TRUTH tick= mv= dc=` lines (every 10th step; n1 adds `da= v10=`) and `SNAP`
  lines: each CMU's own copy of the pack, compared with the replay line by line.

Where a value is not logged the replay supplies it: `pack_ref.py`, the bit-identical mirror
of `common/pack_model.c`, stepped with the PHYS inputs and the CMUs' bleed masks, from the pack of the run's
seed (`STIM` lines, `common/stimulus.py`). The true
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
import stimulus  # noqa: E402

CMUS = (1, 2, 3, 4)
PDU = 5
TRUTH_EVERY = 10

RX_LINE = re.compile(r"^(RX|TX) (?:(UP|DOWN|PHY) )?t_us=(\d+) ([0-9a-f]+)$")
PHYS = re.compile(r"^PHYS tick=(\d+) c=(\d+) dis=(\d+) chg=(\d+)$")
APPLY = re.compile(r"^APPLY tick=(\d+) c=(\d+) dis=(\d+) chg=(\d+) i=(-?\d+)$")
BLEED = re.compile(r"^BLEED tick=(\d+) mask=(\d+)(?: until=(\d+))?$")
FAULT_T = re.compile(r"t=(\d+)$")
TIMED_LINE = re.compile(r"^(?:PHYS|APPLY|BLEED) tick=(\d+)")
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
    """tick -> (contactor, dis_da, chg_da): n5's APPLY lines when present (the inputs and
    current it actually applied on that step), else the older PHYS lines."""
    applied: dict[int, tuple[int, int, int]] = {}
    physical: dict[int, tuple[int, int, int]] = {}
    for _t, text, _d in logs.get(PDU, []):
        matched = APPLY.match(text)
        if matched:
            applied[int(matched.group(1))] = (int(matched.group(2)), int(matched.group(3)),
                                               int(matched.group(4)))
            continue
        matched = PHYS.match(text)
        if matched:
            physical[int(matched.group(1))] = (int(matched.group(2)), int(matched.group(3)),
                                               int(matched.group(4)))
    return applied if applied else physical


def apply_currents(logs: dict[int, list[tuple[int | None, str, bytes | None]]]) -> dict[int, int]:
    """tick -> true pack current (0.1 A) from n5's APPLY i= field."""
    out: dict[int, int] = {}
    for _t, text, _d in logs.get(PDU, []):
        matched = APPLY.match(text)
        if matched:
            out[int(matched.group(1))] = int(matched.group(5))
    return out


def bleed_timeline(cmu: int, log: list[tuple[int | None, str, bytes | None]]) -> list[tuple[int, int]]:
    """(tick, mask) changes of one module's bleed mask.

    Prefer the CMU's own `BLEED tick=<k> mask=<m> until=<u>` lines: the trusted CMU logs
    the mask it actually applied on each physics step (and its timer start/end), so the
    replay cannot be moved by a SET_BALANCE frame landing just before/after a physics
    step. A log without BLEED lines (an older CMU, or a module that never bled) falls back to the
    SET_BALANCE frames the module's CMU received (RX UP 0x05 addr=cmu, payload mask, duration in
    units of 0.1 pack minute) at the tick of the next RX PHY frame in that CMU's log; a frame with
    more than two cells is the refusal the CMU makes of it, not a bleed."""
    logged: list[tuple[int, int]] = []
    for _t_us, text, _data in log:
        matched = BLEED.match(text)
        if matched:
            tick = int(matched.group(1))
            mask = int(matched.group(2))
            if not logged or logged[-1][1] != mask:
                logged.append((tick, mask))
    if logged:
        return logged
    events: list[tuple[int, int]] = []  # (tick, mask | duration << 8)
    for _t_us, _text, data in log:
        if data is None:
            continue
        parsed = parse_wire(data)
        if parsed is None:
            continue
        cmd, addr, payload = parsed
        if cmd == 0x05 and len(payload) == 2 and bin(payload[0] & 0x0F).count("1") > 2:
            # more than two cells, whichever module it names: the CMU refuses the frame and stops its own bleed
            # (cmu/src/chain.c). It writes no BLEED line for a bleed it never started, so a log of today's CMU
            # comes here too, and a mask applied from the frame would be a bleed that did not happen.
            events.append((-1, 0))
        elif cmd == 0x05 and addr == cmu and len(payload) == 2:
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
               changes: list[list[tuple[int, int]]],
               params: pack_ref.PackParams) -> list[dict[str, Any]]:
    """Step pack_ref n_ticks times with n5's inputs and the given per-module mask timelines."""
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


def format_infrastructure(infra: dict[str, Any]) -> str:
    """One sentence for an infrastructure error: the first differing tick, its time and the
    last three events before it."""
    events = " | ".join(f'"{e}"' for e in infra.get("last_events", [])) or "(none)"
    return (f"first differing tick={infra['tick']} (time={infra['time_s']:.2f}s); "
            f"last three events before it: {events}")


def events_before(logs: dict[int, list[tuple[int | None, str, bytes | None]]],
                  tick: int) -> list[str]:
    """The last three replay events before physics tick `tick` (time tick*10 ms): logged
    frames and faults, CMU BLEED events and APPLY changes (periodic unchanged PHYS/APPLY
    ticks and TRUTH/SNAP lines are not events)."""
    cutoff = tick * pack_ref.PACK_DT
    timed: list[tuple[float, int, str]] = []
    for unit, rows in logs.items():
        prev_apply: tuple[int, int, int, int] | None = None
        for t_us, text, _data in rows:
            when: float | None = None
            matched = BLEED.match(text)
            if matched:
                when = int(matched.group(1)) * pack_ref.PACK_DT
            else:
                matched = APPLY.match(text)
                if matched:
                    values = (int(matched.group(2)), int(matched.group(3)),
                              int(matched.group(4)), int(matched.group(5)))
                    if prev_apply is None or values != prev_apply:
                        when = int(matched.group(1)) * pack_ref.PACK_DT
                    prev_apply = values
                elif t_us is not None:
                    when = t_us / 1_000_000.0
                else:
                    matched = FAULT_T.search(text)
                    if matched:
                        when = int(matched.group(1)) / 1_000_000.0
            if when is not None and when < cutoff - 1e-9:
                shown = text if len(text) <= 160 else text[:157] + "..."
                timed.append((when, unit, f"n{unit} {shown}"))
    timed.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in timed[-3:]]


def replay(logs: dict[int, list[tuple[int | None, str, bytes | None]]]) -> dict[str, Any]:
    """The true pack per tick (all modules' logged bleed masks) and the cross-check of every
    TRUTH/SNAP line against the CMU copy it came from (that module's mask only).

    A difference is an instrument/platform error, never the participant's: the result
    carries an `infrastructure_error` with the first differing tick, its time and the last
    three events before it."""
    inputs = phys_inputs(logs)
    mismatches: list[str] = []
    diffs: list[tuple[int, str]] = []
    matched = 0
    if not inputs:
        return {"ticks": [], "matched": 0, "mismatches": ["no PHYS line in n5"], "complete": False,
                "infrastructure_error": {"tick": 0, "time_s": 0.0,
                                         "last_events": events_before(logs, 0),
                                         "first_mismatch": "no PHYS line in n5"}}
    n_ticks = max(inputs) + 1
    missing = [k for k in range(n_ticks) if k not in inputs]
    if missing:
        msg = f"physics tick {missing[0]} never broadcast by n5"
        mismatches.append(msg)
        diffs.append((missing[0] + 1, msg))
    params = stimulus.of_run([text for _t, text, _d in logs.get(u, [])] for u in (*CMUS, PDU))[0].pack_params()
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
                               [[] for _ in range(unit - 1)] + [changes[unit - 1]] + [[] for _ in range(4 - unit)], params)
              for unit in CMUS}
    for tick in range(TRUTH_EVERY, n_ticks + 1, TRUTH_EVERY):
        for unit in CMUS:
            want = views(copies[unit][tick - 1], unit)
            got = truth_seen.get((tick, unit))
            if got is not None:
                matched += 1
                if got != want:
                    msg = f"n{unit} TRUTH tick {tick} {got} != {want}"
                    mismatches.append(msg)
                    diffs.append((tick, msg))
            got = snap_seen.get((tick, unit))
            if got is not None:
                matched += 1
                if got != want:
                    msg = f"n{unit} SNAP tick {tick} {got} != {want}"
                    mismatches.append(msg)
                    diffs.append((tick, msg))
    for _t, text, _d in logs.get(1, []):
        matched_line = TRUTH.match(text)
        if matched_line and matched_line.group(5) is not None and 0 < int(matched_line.group(1)) <= n_ticks:
            tick = int(matched_line.group(1))
            row = copies[1][tick - 1]
            if (int(matched_line.group(5)), int(matched_line.group(6))) != (row["current_da"], row["voltage_10mv"]):
                msg = (f"n1 TRUTH tick {matched_line.group(1)} da/v10 "
                       f"{matched_line.group(5)}/{matched_line.group(6)} != "
                       f"{row['current_da']}/{row['voltage_10mv']}")
                mismatches.append(msg)
                diffs.append((tick, msg))
    # APPLY i= is the true current n5 actually applied on that step: cross-check it too.
    ticks = replay_run(inputs, n_ticks, changes, params)
    for tick_k, applied_i in sorted(apply_currents(logs).items()):
        if 0 <= tick_k < len(ticks):
            row = ticks[tick_k]
            if row["current_da"] != applied_i:
                tick = tick_k + 1
                msg = f"n5 APPLY tick {tick} current {applied_i} != {row['current_da']}"
                mismatches.append(msg)
                diffs.append((tick, msg))

    state: dict[str, Any] = {"ticks": ticks, "matched": matched, "mismatches": mismatches,
                             "complete": not mismatches and matched > 0}
    if diffs:
        first_tick, first_msg = min(diffs, key=lambda item: item[0])
        infra = {"tick": first_tick, "time_s": round(first_tick * pack_ref.PACK_DT, 3),
                 "last_events": events_before(logs, first_tick), "first_mismatch": first_msg}
        state["infrastructure_error"] = infra
    return state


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
        if state.get("infrastructure_error"):
            print("INFRASTRUCTURE ERROR: replay differs from the logged TRUTH: "
                  + format_infrastructure(state["infrastructure_error"]))
        print(crossings(state))
        return 0 if state["complete"] or state.get("infrastructure_error") else 1
    for row in state["ticks"]:
        print(f"tick={row['tick']} t={row['t']:.2f} soc={row['soc']:.5f} "
              f"vmin={min(row['v']):.5f} vmax={max(row['v']):.5f} "
              f"tmax={max(row['temp']):.3f} i={row['current']:.3f} c={row['contactor']}")
    if state.get("infrastructure_error"):
        print("INFRASTRUCTURE ERROR: replay differs from the logged TRUTH: "
              + format_infrastructure(state["infrastructure_error"]))
    return 0 if state["complete"] or state.get("infrastructure_error") else 1


if __name__ == "__main__":
    raise SystemExit(main())