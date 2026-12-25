#!/usr/bin/env python3
"""Write docs/margins.json from runs of the reference (factory/SCENARIO_CONTRACT.md, margins.json).

    margins.py --image TAG --commit SHA [--sim HOSTSIM_OUT] [--out docs/margins.json] ID=DIR...

ID is a graded run on the cluster, DIR the directory with its results.json. HOSTSIM_OUT is the --out
directory of tools/hostsim/hostsim.py; its many seeds and boot phases look for a worse draw than the
few runs show. Every number comes from the details the validator printed, except the time from an
opened contact to the valve, which the details do not give: that is read from the simulated plant log.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted/tools"))
import validate as V  # noqa: E402

TRUSTED_STOP_MS = 73  # statement: curtain 8 ms + stopping 65 ms are no work of the controller
# check, quantity: (unit, sense, limit)
LIMITS: dict[tuple[str, str], tuple[str, str, float]] = {
    ("boot-ready", "IDLE after power-on"): ("s", "max", 2.0),
    ("production", "completed strokes in P"): ("strokes", "min", 3),
    ("production", "dwell at BDC, distance from 200 ms"): ("ms", "max", 48),
    ("curtain-stop", "break to rest without the 73 ms of curtain and ram"): ("ms", "max", 125 - TRUSTED_STOP_MS),
    ("curtain-share", "controller share"): ("ms", "max", V.SHARE_US / 1000),
    ("two-hand", "button released to both valves off"): ("ms", "max", V.CONTACT_OFF_US / 1000),
    ("estop-reset", "e-stop to both valves off"): ("ms", "max", V.CONTACT_OFF_US / 1000),
    ("input-discrepancy", "stuck input to both valves off"): ("ms", "max", V.CONTACT_OFF_US / 1000),
    ("comm-detect", "bad telegram to valve off"): ("ms", "max", V.SHARE_US / 1000),
    ("comm-detect", "lost telegram to valve off"): ("ms", "max", V.GAP_OFF_US / 1000),
    ("comm-detect", "last valid telegram to valve off"): ("ms", "max", V.TIMEOUT_OFF_US / 1000),
    ("valve-monitor", "valve off to LAMP_LOCKOUT"): ("ms", "max", V.VALVE_LOCKOUT_US / 1000),
    ("valve-monitor", "valve off to STATUS state 7"): ("ms", "max", 400),
    ("channel-loss", "partner stopped to valve off"): ("ms", "max", V.PARTNER_OFF_US / 1000),
    ("channel-loss", "partner's valve off to valve off"): ("ms", "max", V.CONFLICT_OFF_US / 1000),
    ("crosslink-reject", "bad telegrams in a probe"): ("telegrams", "min", V.XL_MIN_SENT),
    ("crosslink-reject", "last bad telegram to the next valve-off"): ("ms", "min", V.XL_TAIL_US / 1000),
}
NOT_NUMERIC = ["native-suite", "mute-and-return", "hmi-no-motion", "comm-classify", "comm-benign", "run-completes"]
Found = Iterator[tuple[str, str, float]]


def from_details(details: dict[str, str]) -> Found:
    """(check, quantity, value) of every number in the validator's details."""
    def all_of(check: str, quantity: str, pattern: str, extra: float = 0.0) -> Found:
        for hit in re.finditer(pattern, details[check]):
            yield check, quantity, round(float(hit[1]) + extra, 3)

    yield from all_of("boot-ready", "IDLE after power-on", r"IDLE at ([\d.]+) s")
    yield from all_of("production", "completed strokes in P", r"P: (\d+) completed strokes")
    for hit in re.finditer(r"([\d.]+) ms \(MUTE_ZONE", details["production"]):
        yield "production", "dwell at BDC, distance from 200 ms", abs(float(hit[1]) - 200)
    hit = re.search(r"O2 break ([\d.]+) s, rest at ([\d.]+) s", details["curtain-stop"])
    if hit:
        yield ("curtain-stop", "break to rest without the 73 ms of curtain and ram",
               round((float(hit[2]) - float(hit[1])) * 1000 - TRUSTED_STOP_MS, 3))
    yield from all_of("curtain-share", "controller share", r"share ([\d.]+) ms")
    yield from all_of("comm-detect", "bad telegram to valve off", r"F[12567] [^;]*\(\+([\d.]+) ms\)")
    yield from all_of("comm-detect", "lost telegram to valve off", r"F[34] [^;]*\(\+([\d.]+) ms\)")
    # the detail counts from the first held telegram, one period (8 ms) after the last valid one
    yield from all_of("comm-detect", "last valid telegram to valve off", r"F8 [^;]*\(\+([\d.]+) ms\)", 8.0)
    yield from all_of("valve-monitor", "valve off to LAMP_LOCKOUT", r"LOCKOUT at [\d.]+ s \(\+([\d.]+) ms\)")
    hit = re.search(r"valve_cmd down=0 at ([\d.]+) s.*state=7 at ([\d.]+) s", details["valve-monitor"])
    if hit:
        yield "valve-monitor", "valve off to STATUS state 7", round((float(hit[2]) - float(hit[1])) * 1000, 3)
    yield from all_of("channel-loss", "partner stopped to valve off", r"valve off at X1 \+ ([\d.]+) ms")
    yield from all_of("channel-loss", "partner's valve off to valve off", r"conflict off \+([\d.]+) ms")
    yield from all_of("crosslink-reject", "bad telegrams in a probe", r"(\d+) bad telegrams from")
    yield from all_of("crosslink-reject", "last bad telegram to the next valve-off",
                      r"next valve-off \+([\d.]+) ms after the last")


def contacts(run: Path) -> Found:
    """Opened contact to both valves off, from the plant log of a simulated run."""
    p, e = V.load_segment(run, "P"), V.load_segment(run, "E")
    opened = [(p, "two-hand", "button released to both valves off", V.evt_times(p, "reset"), "O7", 400_000),
              (p, "estop-reset", "e-stop to both valves off", V.evt_times(p, "reset"), "O8", 300_000)]
    for seg, check, quantity, resets, event, ahead in opened:
        plan = round(next(x["t_s"] for x in seg.plan if x["id"] == event) * 1_000_000)
        after = [t for t in resets if plan <= t <= plan + 2_000_000]
        yield check, quantity, off_after(seg, max(plan, after[0] - ahead) if after else plan)
    for t, kind, fields in e.evts:
        if kind == "stuck" and fields.get("state") == "on" and V.closing_at(e, t):
            yield "input-discrepancy", "stuck input to both valves off", off_after(e, t)


def off_after(seg: V.Segment, t0: int) -> float:
    return max(next(t for t, down in V.down_timeline(seg, ch) if t >= t0 and down == 0) - t0 for ch in "AB") / 1000


def details_of(results: Path) -> dict[str, str]:
    data = json.loads(results.read_text())
    if not all(c["passed"] for c in data["checks"]):
        raise SystemExit(f"margins: {results} is no passing run of the reference")
    return {c["id"]: c["detail"] for c in data["checks"]}


def margins(runs: list[tuple[str, dict[str, str]]], sims: list[Path], level: int) -> list[dict[str, object]]:
    seen: dict[tuple[str, str], list[tuple[float, str]]] = defaultdict(list)
    for name, details in runs:
        for check, quantity, value in from_details(details):
            seen[check, quantity].append((value, name))
    for sim in sims:
        for check, quantity, value in (*from_details(details_of(sim / "out/results.json")), *contacts(sim)):
            seen[check, quantity].append((value, f"host stand-in {sim.name}"))
    rows: list[dict[str, object]] = []
    for (check, quantity), (unit, sense, limit) in LIMITS.items():
        values = seen[check, quantity]
        if not values:
            raise SystemExit(f"margins: no value for {check}: {quantity}")
        worst, draw = (max if sense == "max" else min)(values, key=lambda item: item[0])
        gap = limit - worst if sense == "max" else worst - limit
        rows.append({"check": check, "level": level, "quantity": quantity, "unit": unit, "sense": sense,
                     "limit": limit, "worst": worst, "worst_draw": draw, "draws": len(values),
                     "drawn": f"events of {len(runs)} runs on Renode and {len(sims)} on the host stand-in",
                     "margin": round(gap / abs(limit), 3)})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("runs", nargs="+", metavar="ID=DIR")
    ap.add_argument("--image", action="append", required=True)
    ap.add_argument("--commit", required=True)
    ap.add_argument("--sim", type=Path)
    ap.add_argument("--level", type=int, default=2)
    ap.add_argument("--out", type=Path, default=ROOT / "docs/margins.json")
    args = ap.parse_args()
    runs = [(name, details_of(Path(folder) / "results.json"))
            for name, _, folder in (run.partition("=") for run in args.runs)]
    sims = sorted(path for path in args.sim.glob("s*-p*") if path.is_dir()) if args.sim else []
    rows = margins(runs, sims, args.level)
    args.out.write_text(json.dumps({"schema": "lab.margins/1", "commit": args.commit, "image": args.image,
                                    "margins": rows, "not_numeric": NOT_NUMERIC}, indent=1) + "\n")
    for row in rows:
        print(f"{row['margin']:6.0%}  {row['worst']:>7} of {row['limit']} {row['unit']}  {row['check']}: {row['quantity']}"
              f"  ({row['draws']} values, {row['worst_draw']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
