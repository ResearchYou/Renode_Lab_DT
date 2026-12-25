#!/usr/bin/env python3
"""docs/margins.json: how far the reference stays from every numeric limit of a check.

    margins.py --image TAG --commit SHA LEVEL=RUN [LEVEL=RUN ...] > docs/margins.json
    margins.py --twin DIR [DIR ...]     # the worst of each limit over host twin logs, as a table

RUN is a folder with results.json and logs/ of a passed run of the image. The limits are check_bms.py's
own constants; "min" rows are the lower end of a window. One row per limit and level.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_bms as c  # noqa: E402

CPU_BUDGET_S = 1200  # run_bms.sh
LIMIT_CHANGES = [  # copied into margins.json
    {"date": "2026-12-25", "check": "comms-loss", "quantity": "limits 0/0 after the last good data", "from": 500, "to": 700, "unit": "ms",
     "why": "data counts as old at 500 ms, and two slots to act on it; a right BMU that waits 12 ms before READ_ALL needs 495 ms"},
    {"date": "2026-12-25", "check": "soc-accuracy", "quantity": "gap between two STATUS", "from": 500, "to": 650, "unit": "ms",
     "why": "the statement asks for a period of 500 ms, and a slot that slips makes that a gap of up to 587 ms"},
]
NOT_NUMERIC = ["chain-crc", "auto-address", "status-report", "limits-table"]
Row = tuple[str, str, str, str, float, float, float]  # check, quantity, unit, sense, limit, value, scale


def first(times: list[int], after: int) -> int:
    return min(t for t in times if t > after)


def rows(dump: Path, cpu_s: float | None = None) -> list[Row]:
    logs = c.load(dump)
    stim, state, end = c.run_stimulus(logs)[0], c.truth_state(logs), c.run_end_us(logs)
    out: list[Row] = []

    def add(check: str, quantity: str, unit: str, sense: str, limit: float, value: float, scale: float = 0.0) -> None:
        out.append((check, quantity, unit, sense, limit, round(value, 3), scale))

    if cpu_s is not None:
        add("run-completes", "processor time of the simulation", "s", "max", CPU_BUDGET_S, cpu_s)
    snaps = [e.t_us for e, (_c, addr, _p) in c.frames(logs[1], "RX", "UP", c.SNAPSHOT) if addr == 0]
    reads = [e.t_us for e, (_c, addr, _p) in c.frames(logs[1], "RX", "UP", c.READ_ALL) if addr == 0]
    gaps = sorted(b - a for a, b in zip(snaps, snaps[1:]) if not (a < stim.f4_end_us + 300_000 and b > stim.f4_start_us))
    median, p95 = gaps[len(gaps) // 2] / 1e3, gaps[int(len(gaps) * 0.95)] / 1e3
    add("measure-rate", "median gap of the pairs, away from 100 ms", "ms", "max", 10, abs(median - 100))
    add("measure-rate", "p95 gap of the pairs", "ms", "max", c.MEASURE_P95_US / 1e3, p95, c.MEASURE_P95_US / 1e3 - 100)
    add("snapshot-sync", "READ_ALL after its SNAPSHOT", "ms", "max", 20, max(first(reads, t) - t for t in snaps[:-1]) / 1e3)
    limits = c.limits_frames(logs[5])
    add("limits-rate", "gap between two LIMITS", "ms", "max", c.LIMITS_MAX_GAP_US / 1e3,
        max(b[0] - a[0] for a, b in zip(limits, limits[1:])) / 1e3)

    asks = [(e.t_us, p[0]) for e, (_c, _a, p) in c.frames(logs[5], "RX", cmd=c.PDU_CONTACTORS)]
    ask = next(t for t, s in asks if s == 1)
    off = next(t for t, s in asks if s == 0 and t > ask)
    again = next(t for t, s in asks if s == 1 and t > off)
    for quantity, value, low, high in (("all open after the precharge request", off - ask, 380, 470),
                                       ("retry after all open", again - off, 180, 220)):
        nominal = 400 if low == 380 else 200
        add("precharge", quantity + ", late", "ms", "max", high, value / 1e3, high - nominal)
        add("precharge", quantity + ", early", "ms", "min", low, value / 1e3, nominal - low)

    module3 = [t for t, _s in c.module3_records(logs)]
    back = first(module3, stim.f4_end_us - 1)
    good = [t for t, recs, stale in c.answers_at_bmu(logs) if stale is None]
    last = max(t for t in good if t <= stim.f4_start_us + 20_000)
    zero = next(t for t, d, g in limits if t > last and d == g == 0)
    add("comms-loss", "limits 0/0 after the last good data", "ms", "max", c.F4_LIMITS_WITHIN_US / 1e3, (zero - last) / 1e3)
    add("comms-loss", "module 3 back after the link returns", "ms", "max", 300, (back - stim.f4_end_us) / 1e3)
    add("comms-loss", "limits above 0 after module 3 is back", "ms", "max", 1000,
        (next(t for t, d, g in limits if t > back and d + g) - back) / 1e3)

    t_bad = c.f5_bad_record(logs).t_us
    n4 = [e.t_us for e, (_c, addr, _p) in c.frames(logs[4], "RX", "UP", c.READ_ALL) if addr == 0]
    add("bad-record", "F5: another READ_ALL at n4", "ms", "max", (c.F5_REREAD_US + c.F5_REREAD_SLACK_US) / 1e3,
        (first(n4, t_bad) - t_bad) / 1e3)
    t_stale = c.stale_seq_event(logs)[0]
    t_zero = next(t for t, d, g in limits if t > t_stale and d == g == 0)
    add("bad-record", "F9: limits 0/0 after the stale round", "ms", "max", 500, (t_zero - t_stale) / 1e3)
    add("bad-record", "F9: limits above 0 again", "ms", "max", 1000,
        (next(t for t, d, g in limits if t > t_zero and d + g) - t_zero) / 1e3)

    current = c.currents_by_tick(logs)
    opened = c.opening_events(logs[5])[-1][0]
    window = range((opened - c.OPEN_HOLD_US) // c.TICK_US, opened // c.TICK_US + 1)
    add("contactor-under-load", "true current in the 120 ms before the opening", "A", "max", c.OPEN_CURRENT_DA / 10,
        max(abs(current.get(k, 0)) for k in window) / 10)
    ov = next(t for t, recs, _s in c.answers_at_bmu(logs)
              if t >= stim.f7_start_us and max(max(r["mv"]) for r in recs.values()) >= 4200)
    held, due = 0, 0
    for tick in range(ov // c.TICK_US, max(current) + 1):
        held = held + 1 if abs(current.get(tick, 0)) <= c.OPEN_CURRENT_DA else 0
        if held * c.TICK_US >= c.OPEN_HOLD_US:
            due = tick * c.TICK_US
            break
    add("contactor-under-load", "opening after 120 ms within 50 A", "ms", "max", c.OPEN_WITHIN_US / 1e3, max(0, opened - due) / 1e3)
    status = c.status_samples(logs[5])
    flag = next(s[0] for s in status if s[0] > ov and s[5] & c.FLAG_OV)
    add("contactor-under-load", "OV flag after the first record with 4.200 V", "ms", "max", c.OV_FLAG_WITHIN_US / 1e3, (flag - ov) / 1e3)

    ticks = state["ticks"]
    add_physics(add, logs, ticks, limits)
    times = [c.STATUS_FROM_US, *(s[0] for s in status if s[0] > c.STATUS_FROM_US), end]
    add("soc-accuracy", "gap between two STATUS", "ms", "max", c.STATUS_MAX_GAP_US / 1e3, max(b - a for a, b in zip(times, times[1:])) / 1e3)
    errors = [(s[0], abs(s[1] / 10 - row["soc"] * 100)) for s in status for row in [c.true_at(state, s[0])] if row]
    ranked = sorted(e for _t, e in errors)
    add("soc-accuracy", "SoC error that 90 % of the frames stay under", "points", "max", c.SOC_TOL_PCT, ranked[int(0.9 * len(ranked))])
    add("soc-accuracy", "SoC error from 17 s on", "points", "max", c.SOC_TOL_REST_PCT, max(e for t, e in errors if t >= 17_000_000))
    return out


def add_physics(add: Any, logs: dict[int, list[Any]], ticks: list[dict[str, Any]], limits: list[tuple[int, int, int]]) -> None:
    aged, loose = c.pack_ref.PACK_AGED_CELL, c.pack_ref.PACK_LOOSE_MODULE
    # voltages and temperatures: the size of the limit says nothing, the scale is the band the limits work in
    add("charge-taper", "largest true cell", "V", "max", c.OV_LIMIT_V, max(max(r["v"]) for r in ticks), 0.05)
    changes = c.limit_steps(logs[5], 1)
    for volts, want in c.TAPER_STEPS:
        cross = next((r["t"] for r in ticks if max(r["v"]) >= volts and r["t"] <= 13), None)
        if cross is not None:
            step = next(t / 1e6 for t, v in changes if abs(v - want) <= 1 and t / 1e6 >= cross - 1)
            add("charge-taper", f"step at {volts:.2f} V against the crossing", "ms", "max", 200, abs(step - cross) * 1e3)
    add("undervoltage", "smallest true cell", "V", "min", c.UV_HARD_V, min(min(r["v"]) for r in ticks), 1.4)
    add("undervoltage", "cell 6", "V", "min", c.UV_CELL6_V, min(r["v"][aged] for r in ticks), 1.35)
    add("thermal", "hottest true module", "degC", "max", c.TEMP_CUT_C, max(max(r["temp"]) for r in ticks), 10)
    cross = next(r["t"] for r in ticks if r["temp"][loose] >= c.TEMP_DERATE_C)
    derated = next(t / 1e6 for t, d, _g in limits if t / 1e6 >= cross - 0.02 and d < 600)
    add("thermal", "derating after module 3 crossed 50 degC", "ms", "max", 200, (derated - cross) * 1e3)
    add("chain-utilization", "busiest segment", "%", "max", 40,
        float(c.re.search(r"busy ([\d.]+)%", c.check_chain_utilization(logs)[1])[1]))
    over = [r["v"][k] - min(r["v"][(m - 1) * 4:m * 4]) for t, m, mask, _d in c.balance_decisions(logs) if mask
            for r in [ticks[t // c.TICK_US]] for k in range((m - 1) * 4, m * 4) if mask >> (k % 4) & 1]
    add("balancing", "a bled cell above its module minimum", "mV", "min", c.BALANCE_MARGIN_V * 1e3, min(over) * 1e3)
    masks = {u: c.truth.bleed_timeline(u, [(e.t_us, e.text, e.data) for e in logs[u]]) for u in c.CMUS}
    longest = 0
    for changes_of in masks.values():
        run = 0
        for r, mask in c.with_mask(ticks, changes_of):
            run = run + 1 if mask and r["current"] > 0.5 else 0
            longest = max(longest, run)
    add("balancing", "bleed into a discharge", "s", "max", c.BALANCE_OVERRUN_S, longest * 0.01)
    rest = sum(0.01 for r, mask in c.with_mask(ticks, masks[4]) if mask & 1 and 13 <= r["t"] < 16)
    add("balancing", "cell 13 bled in the rest", "s", "min", c.BALANCE_CELL13_S, rest)


def margin(sense: str, limit: float, value: float, scale: float) -> float:
    return round((limit - value if sense == "max" else value - limit) / (scale or abs(limit)), 3)


def worst_of(runs: list[tuple[int, str, list[Row]]], drawn: str) -> list[dict[str, Any]]:
    out: dict[tuple[str, int, str], dict[str, Any]] = {}
    for level, draw, measured in runs:
        for check, quantity, unit, sense, limit, value, scale in measured:
            row = {"check": check, "level": level, "quantity": quantity, "unit": unit, "sense": sense, "limit": limit,
                   "worst": value, "worst_draw": draw, "draws": 1, "drawn": drawn, **({"scale": scale} if scale else {}),
                   "margin": margin(sense, limit, value, scale)}
            before = out.get((check, level, quantity))
            if before:
                row["draws"] = before["draws"] + 1
                if before["margin"] <= row["margin"]:
                    row.update({k: before[k] for k in ("worst", "worst_draw", "margin")})
            out[check, level, quantity] = row
    return list(out.values())


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--twin", action="store_true")
    parser.add_argument("--image", action="append")
    parser.add_argument("--commit")
    parser.add_argument("runs", nargs="+", metavar="LEVEL=RUN")
    args = parser.parse_args()
    if args.twin:
        for row in worst_of([(0, Path(run).name, rows(Path(run))) for run in args.runs], "host twin"):
            print(f"{row['margin']:6.2f}  {row['check']:22} {row['quantity']:48} {row['worst']:9} of {row['limit']} "
                  f"{row['unit']}  ({row['worst_draw']}, {row['draws']} runs)")
        return 0
    if not args.image or not args.commit:
        parser.error("--image and --commit are needed")
    measured = []
    for level, run in (text.split("=", 1) for text in args.runs):
        results = json.loads((Path(run) / "results.json").read_text())
        if not results["passed"]:
            raise SystemExit(f"{run} did not pass: margins come from reference runs only")
        cpu = json.loads((Path(run) / "renode.json").read_text())["cpu_seconds"]
        measured.append((int(level), f"seed {results['run']['seed']}", rows(Path(run) / "logs", cpu)))
    print(json.dumps({"schema": "lab.margins/1", "commit": args.commit, "image": args.image,
                      "margins": worst_of(measured, "seeds of whole runs on Renode"), "limit_changes": LIMIT_CHANGES, "not_numeric": NOT_NUMERIC}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
