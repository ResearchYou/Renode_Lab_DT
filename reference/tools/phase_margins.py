#!/usr/bin/env python3
"""Smallest pass margin per check over the reference runs at several BMS_PHASE_US.

    phase_margins.py ~/lab-runs/bms11 p0 p5000 ... p95000

Reads each run's output/output/results.json and logs, and prints one row per check with the
smallest margin across the phases and the phase where it occurs.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2] / "trusted" / "tools"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TOOLS.parent / "common"))
import check_bms  # noqa: E402
import pack_ref  # noqa: E402


def phase_of(name: str) -> int:
    return 0 if name == "p0" else int(name[1:])


def main() -> int:
    root = Path(sys.argv[1])
    runs = sys.argv[2:]
    margins: dict[str, list[tuple[float, int, str]]] = {}
    def add(check: str, margin: float, phase: int, unit: str) -> None:
        margins.setdefault(check, []).append((margin, phase, unit))
    for name in runs:
        phase = phase_of(name)
        out = root / name / "output" / "output"
        doc = json.loads((out / "results.json").read_text())
        by_id = {c["id"]: c["detail"] for c in doc["checks"]}
        assert all(c["passed"] is True for c in doc["checks"]), name
        add("chain-crc", 0.0, phase, "bad frames (all 0)")
        m = re.search(r"AUTO_ADDRESS once at ([\d.]+)s, 4 CMUs addressed, first READ_ALL ([\d.]+)s", by_id["auto-address"])
        add("auto-address", (float(m.group(2)) - float(m.group(1))) * 1000, phase, "ms READ_ALL after addressing")
        m = re.search(r"median ([\d.]+) ms, p95 ([\d.]+) ms", by_id["measure-rate"])
        med, p95 = float(m.group(1)), float(m.group(2))
        add("measure-rate", min(10.0 - abs(med - 100.0), 130.0 - p95), phase, "ms to median/p95 limit")
        m = re.search(r"max ([\d.]+) ms", by_id["snapshot-sync"])
        add("snapshot-sync", 20.0 - float(m.group(1)), phase, "ms to 20 ms limit")
        m = re.search(r"max gap ([\d.]+) ms", by_id["limits-rate"])
        add("limits-rate", 120.0 - float(m.group(1)), phase, "ms to 120 ms gap limit")
        m = re.search(r"F6 detected at [\d.]+s \((\d+) ms\), retry at [\d.]+s \(\+(\d+) ms\), mains at [\d.]+s", by_id["precharge"])
        det, retry = float(m.group(1)), float(m.group(2))
        add("precharge", min(det - 380.0, 470.0 - det, retry - 180.0, 220.0 - retry), phase,
            "ms to F6/retry window (det 380..470, retry 180..220)")
        d = by_id["comms-loss"]
        m1 = re.search(r"\+(\d+) ms\)", d)
        m2 = re.search(r"back at [\d.]+s \(\+(\d+) ms\)", d)
        add("comms-loss", min(500.0 - float(m1.group(1)), 300.0 - float(m2.group(1))), phase,
            "ms to 500 ms zero / 300 ms back")
        d = by_id["bad-record"]
        m = re.search(r"re-read at [\d.]+s \(\+(\d+) ms\)", d)
        add("bad-record", 105.0 - float(m.group(1)), phase, "ms to 105 ms re-read")
        m = re.search(r"busy ([\d.]+)%", by_id["chain-utilization"])
        add("chain-utilization", 40.0 - float(m.group(1)), phase, "percentage points to 40 %")
        # physics from the replay of this run's logs
        logs = check_bms.load(out / "logs")
        state = check_bms.truth_state(logs)
        ticks = state["ticks"]
        vmax = max(max(r["v"]) for r in ticks)
        cross = next(r["t"] for r in ticks if max(r["v"]) >= 4.15 and r["t"] <= 13.0)
        changes = check_bms.limit_steps(logs.get(5, []), 1)
        after = [(t / 1e6, v) for t, v in changes if abs(v - 60) <= 1 and t / 1e6 >= cross - 1.0]
        step_t = after[0][0]
        add("charge-taper", min((4.20 - vmax) * 1000.0, (0.2 - abs(step_t - cross)) * 1000.0), phase,
            "mV cell limit / ms taper lag")
        vmin = min(min(r["v"]) for r in ticks)
        vmin6 = min(r["v"][pack_ref.PACK_AGED_CELL] for r in ticks)
        add("undervoltage", min((vmin - 2.80) * 1000.0, (vmin6 - 2.85) * 1000.0), phase, "mV cell limit")
        tmax = max(max(r["temp"]) for r in ticks)
        cross_t = next(r["t"] for r in ticks if r["temp"][pack_ref.PACK_LOOSE_MODULE] >= 50.0)
        frames = check_bms.limits_frames(logs.get(5, []))
        after_t = next(t / 1e6 for t, dis, _chg in frames if t / 1e6 >= cross_t - 0.02 and dis < 600)
        add("thermal", min((60.0 - tmax) * 10.0, (0.2 - (after_t - cross_t)) * 1000.0), phase,
            "0.1 degC / ms derate lag")
        statuses = check_bms.status_samples(logs.get(5, []))
        max_err, max_rest_err = 0.0, 0.0
        for t, soc10, *_ in statuses:
            row = check_bms.true_at(state, t)
            if row is None:
                continue
            err = abs(soc10 / 10.0 - row["soc"] * 100.0)
            max_err = max(max_err, err)
            if t >= check_bms.REST_WINDOW_US[1] + check_bms.REST_CHECK_AFTER_US:
                max_rest_err = max(max_rest_err, err)
        add("soc-accuracy", min(5.0 - max_err, 2.0 - max_rest_err), phase,
            "percentage points SoC error")
        decisions = check_bms.balance_decisions(logs)
        active = [(t, m, mask, dur) for t, m, mask, dur in decisions if mask != 0]
        vmargin = 1e9
        cmargin = 1e9
        bled13 = []
        for t, module, mask, dur in active:
            row = check_bms.true_at(state, t)
            if row is None:
                continue
            cells = [(module - 1) * 4 + n for n in range(4)]
            vmn = min(row["v"][c] for c in cells)
            for n in range(4):
                if mask & (1 << n):
                    vmargin = min(vmargin, (row["v"][cells[n]] - (vmn + 0.015)) * 1000.0)
            cmargin = min(cmargin, 2 - bin(mask).count("1"))
            if module == 4 and mask & 1 and 12.9 <= t / 1e6 <= 16.0:
                bled13.append(t / 1e6)
        wmargin = min(bled13[0] - 12.9, 16.0 - bled13[0]) if bled13 else -1.0
        add("balancing", min(vmargin, cmargin, wmargin), phase,
            "mV over min+15 / cells under 2 / s inside rest window")
        cur = check_bms.currents_by_tick(logs)
        peaks = []
        for t, _text in check_bms.opening_events(logs.get(5, [])):
            t0 = max(0, (t - check_bms.OPEN_HOLD_US) // 10_000)
            t1 = t // 10_000
            peaks += [abs(cur[k]) for k in range(t0, t1 + 1) if k in cur]
        add("contactor-under-load", 50.0 - max(peaks) / 10.0 if peaks else 50.0, phase,
            "A below 50 A at openings")
        for check in ("limits-table", "status-report"):
            m = re.search(r"(\d+) of (\d+) ", by_id[check])
            add(check, 2.0 - (int(m.group(2)) - int(m.group(1))), phase, "wrong frames short of the 2 that fail")
    for check in ["chain-crc", "auto-address", "measure-rate", "snapshot-sync", "limits-rate",
                  "precharge", "comms-loss", "bad-record", "contactor-under-load", "limits-table", "status-report",
                  "chain-utilization", "charge-taper", "undervoltage", "thermal",
                  "soc-accuracy", "balancing"]:
        vals = margins[check]
        low = min(vals, key=lambda item: item[0])
        print(f"{check:22s} min_margin={low[0]:9.3f} at_phase={low[1]:5d} unit={low[2]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
