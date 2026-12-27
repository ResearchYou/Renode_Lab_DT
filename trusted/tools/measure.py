#!/usr/bin/env python3
"""Measurements of a uv03 pod output directory (SPEC section 9 / brief items 2-4).

    measure.py OUTPUT_DIR [--json]

Reads only the collected logs and time.txt files; every number is derived from a log
line quoted in the report.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import logparse  # noqa: E402

CYCLES_PER_US = 168.0
LAMPWRITE_RE = re.compile(r"^SMOKE LAMPWRITE i=(\d+) cyc0=(\d+) cyc1=(\d+) at=(\d+)$")


def stats(vals):
    if not vals:
        return {"n": 0}
    return {"n": len(vals), "min": min(vals), "median": statistics.median(vals),
            "max": max(vals), "values": list(vals)}


def parse_time(path: Path):
    wall = rss = None
    if not path.is_file():
        return {"wall_s": None, "maxrss_kb": None}
    for line in path.read_text(errors="replace").splitlines():
        if "Elapsed (wall clock)" in line:
            t = line.split(": ")[-1].strip()
            try:
                parts = [float(x) for x in t.split(":")]
                if len(parts) == 2:
                    wall = parts[0] * 60 + parts[1]
                else:
                    wall = parts[-1]
            except ValueError:
                pass
        elif "Maximum resident set size" in line:
            try:
                rss = int(line.split(":")[-1].strip())
            except ValueError:
                pass
    return {"wall_s": wall, "maxrss_kb": rss}


def edges_in(edges, lamp, t0=-1, t1=1 << 62):
    return [e for e in edges if e.lamp == lamp and t0 <= e.t_us <= t1]


def measure_one(d: Path):
    out = {"dir": str(d)}
    lamp_path = d / "lamps0.log"
    if not lamp_path.is_file():
        return out
    lamps = logparse.parse_lamps(lamp_path.read_text())
    non0 = [e for e in lamps if e.t_us > 0]
    out["FW_BOOT_US"] = min((e.t_us for e in non0), default=None)
    out["first_edges"] = [(e.t_us, e.lamp, e.level) for e in non0[:6]]
    # LAMP_WRITE from the 20 stamped writes
    console = d / "console0.log"
    lw = []
    if console.is_file():
        stamps = []
        for line in console.read_text(errors="replace").splitlines():
            m = LAMPWRITE_RE.match(line.strip())
            if m:
                stamps.append(tuple(int(m.group(i)) for i in range(1, 5)))
        # consecutive lamp writes produce edges on MAIN_Y (bits 1) after the first
        # iteration; pair each stamped write with the first edge at or after its cyc0
        all_edges = [e for e in lamps if e.t_us > 0]
        used = set()
        for i, cyc0, cyc1, at in stamps:
            # edge is the first edge whose timestamp is >= cyc0/168 - 10 us
            approx = cyc0 / CYCLES_PER_US
            cand = [e for e in all_edges if e.line_no not in used and abs(e.t_us - approx) < 5000]
            if not cand:
                continue
            e = min(cand, key=lambda x: abs(x.t_us - approx))
            used.add(e.line_no)
            lw.append({"i": i, "edge_us": e.t_us, "cyc0_us": round(approx, 3),
                       "cyc1_us": round(cyc1 / CYCLES_PER_US, 3),
                       "latency_us": round(e.t_us - approx, 3),
                       "between_cycles_us": round((cyc1 - cyc0) / CYCLES_PER_US, 3),
                       "lamp": e.lamp})
    out["LAMP_WRITE"] = stats([x["latency_us"] for x in lw])
    out["LAMP_WRITE_between_cycles_us"] = stats([x["between_cycles_us"] for x in lw])
    out["LAMP_WRITE_samples"] = lw[:20]
    # CONTROL_LOOP: unique timestamps of edges in the 1 ms pattern window,
    # collapsing the 1 us ISR/GPIO update pairs seen at the same edge
    raw_ts = sorted({e.t_us for e in lamps if 500_000 <= e.t_us <= 10_500_000})
    ts = []
    for t in raw_ts:
        if not ts or t - ts[-1] > 5:
            ts.append(t)
    diffs = [b - a for a, b in zip(ts, ts[1:])]
    if diffs:
        out["CONTROL_LOOP_US"] = {"n": len(diffs), "min": min(diffs),
                                  "median": statistics.median(diffs), "max": max(diffs),
                                  "jitter_us": max(diffs) - min(diffs)}
    # inputs
    io_path = d / "io0.log"
    if io_path.is_file():
        io = logparse.parse_io(io_path.read_text())
        out["straps"] = [(e.kind, e.level) for e in io if e.kind.startswith("STRAP")]
        btn = [(e.t_us, e.level) for e in io if e.kind == "BTN"]
        # group presses: a new press starts at a rising edge > 50 ms after previous edge
        firsts = []
        for t, lv in btn:
            if lv == 1 and (not firsts or t - firsts[-1] > 50_000):
                firsts.append(t)
        # reactions on PED_R
        pedr = [e.t_us for e in lamps if e.lamp == "PED_R"]
        reactions = []
        for t in firsts:
            after = [u for u in pedr if u >= t]
            if after:
                reactions.append(after[0] - t)
        out["button_edges_delivered"] = {
            "io_edges": len(btn), "lamp_edges": len(pedr),
            "presses": len(firsts),
            "edges_per_press": [sum(1 for u in pedr if t <= u <= t + 140_000)
                                for t in firsts],
            "io_edges_per_press": [sum(1 for u, _ in btn if t <= u <= t + 140_000)
                                   for t in firsts],
        }
        out["button_reactions_us"] = stats(reactions)
        fa = [e.t_us for e in io if e.kind == "FAULT_ASSERT"]
        pedg = [e.t_us for e in lamps if e.lamp == "PED_G"]
        freq = []
        for t in fa:
            after = [u for u in pedg if u >= t]
            if after:
                freq.append(after[0] - t)
        out["fault_reactions_us"] = stats(freq)
        # press hold from io: first rising edge of press to its release (last edge in group)
        holds = []
        for t in firsts:
            group = [u for u, lv in btn if t <= u <= t + 140_000]
            if group:
                holds.append(max(group) - t)
        out["press_hold_ms"] = stats(holds)
    return out


def measure_five(d: Path):
    out = {"dir": str(d)}
    bus_path = d / "bus.log"
    if not bus_path.is_file():
        return out
    bus = logparse.parse_bus(bus_path.read_text())
    out["bus_frames"] = len(bus)
    out["bus_crc_bad"] = sum(1 for f in bus if not f.crc_ok)
    out["BOOT_ALIVE_US"] = bus[0].t_us if bus else None
    centre_path = d / "centre.log"
    if centre_path.is_file():
        try:
            ce = logparse.parse_centre(centre_path.read_text())
        except logparse.LogParseError:      # the C# centre's own form since uv06
            ce = []
        out["centre_events"] = len(ce)
        deltas = []
        spans = []
        prev1 = None
        total_c1 = 0
        cyc1_us_list = []
        for ev in ce:
            if prev1 is not None:
                total_c1 += (ev.cyc1 - prev1) & 0xFFFFFFFF
            else:
                total_c1 = ev.cyc1
            prev1 = ev.cyc1
            cyc1_us_list.append(total_c1 / CYCLES_PER_US)
        for ev, f, c1us in zip(ce, bus, cyc1_us_list):
            deltas.append(round(f.t_us - c1us, 3))
            spans.append(round((ev.cyc1 - ev.cyc0) / CYCLES_PER_US, 3))
        out["UART_TX_US"] = stats(deltas)
        out["UART_TX_span_us"] = stats(spans)
        if ce:
            out["centre_first"] = {"kind": ce[0].kind, "at_ms": ce[0].t_at_ms,
                                   "cyc0_us": round(ce[0].cyc0 / CYCLES_PER_US, 3)}
    bcast = [f for f in bus if f.data[1] == 0x02]
    out["bcast_frames"] = len(bcast)
    nodes = []
    for i in range(4):
        lp = d / f"lamps{i}.log"
        if not lp.is_file():
            continue
        lamps = logparse.parse_lamps(lp.read_text())
        pedg = [e.t_us for e in lamps if e.lamp == "PED_G"]
        reactions = []
        for f in bcast:
            after = [u for u in pedg if u >= f.t_us]
            if after:
                reactions.append(after[0] - f.t_us)
        # 1 s local edges: PED_R
        pedr = [e.t_us for e in lamps if e.lamp == "PED_R" and e.t_us > 0]
        drift = None
        ppm = None
        if len(pedr) >= 2:
            drift = (pedr[-1] - pedr[0]) - (len(pedr) - 1) * 1_000_000
            slope = (pedr[-1] - pedr[0]) / (len(pedr) - 1)
            ppm = round((1_000_000.0 - slope) / slope * 1_000_000.0, 1)
        nodes.append({"node": i, "bcast_reactions_us": stats(reactions),
                      "bcast_reaction_list": reactions,
                      "ped_r_edges": len(pedr),
                      "ped_r_first": pedr[0] if pedr else None,
                      "ped_r_last": pedr[-1] if pedr else None,
                      "drift_us_over_run": drift,
                      "measured_ppm": ppm,
                      "good_frames": len(pedg)})
    out["nodes"] = nodes
    # broadcast reception/reaction of the first broadcast frame
    if bcast:
        t0 = bcast[0].t_us
        one = []
        for i in range(4):
            lp = d / f"lamps{i}.log"
            if lp.is_file():
                lamps = logparse.parse_lamps(lp.read_text())
                pedg = [e.t_us for e in lamps if e.lamp == "PED_G" and e.t_us >= t0]
                one.append({"node": i, "reaction_us": (pedg[0] - t0) if pedg else None,
                            "abs_us": pedg[0] if pedg else None})
        out["first_bcast_react"] = {"bus_t_us": t0, "nodes": one}
    # reactions for the first 20 broadcast frames separated by node
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    base = args.out
    if (base / "output").is_dir():
        base = base / "output"
    res = {"base": str(base)}
    one = base / "one"
    if one.is_dir():
        res["one"] = measure_one(one)
        res["one"]["time"] = parse_time(one / "time.txt")
    for label in ("five60a", "five60b", "five90a", "five90b",
                  "fallback60a", "fallback60b", "fallback90a", "fallback90b",
                  "one_fix"):
        d = base / label
        if d.is_dir():
            r = measure_one(d) if label == "one_fix" else measure_five(d)
            r["time"] = parse_time(d / "time.txt")
            res[label] = r
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())