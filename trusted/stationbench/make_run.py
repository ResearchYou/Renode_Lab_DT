#!/usr/bin/env python3
"""Station-bench stimulus for one seed: the eight detector-bench traces as RESD streams and the
gen_resc.py command lines that run them on the station firmware.

    python3 trusted/stationbench/make_run.py --seed 1 --level 1 --out DIR

The default measuring layout is the one of qn20: trace 0..5 become S1..S6 of the six-station run
(DIR/six/S1.resd .. S6.resd) and traces 6 and 7 become S1 and S2 of the two-station run
(DIR/two/S1.resd, S2.resd). With --audit (the grader's stage of qn21) the layout is two runs of
n7 and six stations, 62 virtual s each, all running the station firmware under test:
  a: S1..S6 carry traces 0..5
  b: S1 and S2 carry traces 6 and 7 (judged); S3..S6 repeat traces 0..3 (not judged), so six
     stations answer in both runs.
Each RESD is 60 s at 100 Hz: (0,0,ug_of_steps(step)) with bench_traces.ug_of_steps(), the
micro-g value the bench loop decodes every 14-bit step to, gravity included in the trace's Z.

The measuring run has no fault flags (no F4, F5, F6, F7). The audit runs carry the two faults a
network run of the seed draws for n7: the beacon gap F5 (draw_run.draw(seed, level=level)
.f5_first_sf, draw_run.F5_SKIPS beacons, gen_resc --f5-origin-ms = f5_first_sf * 200 - 3000 as
draw_run.write() writes it) and the lost ACKs F6 (draw_run.draw(...).pick_nacks through
truth.json). F4 is left out: it is the noise n7 injects into S4's first PICK on the radio, not a
fault of n7's beacon/ACK state. No draw is invented here.

The stations' crystals drift as a network run draws them (draw_run.draw(seed, level=level)
.drift_ppm, or the values the grader passes from the network run's own draw), written into each
run's truth.json so gen_resc.py sets the NVIC frequency from it.

Time axis: QnAccel plays the RESD from virtual time 0, sample i at i * 10 ms. gen_resc.py boots
station k at BOOT_OFFSET_MS[k] and sets QnAccel Skip = accel_skip(boot_ms) = boot_ms // 10 + 1,
so the first sample delivered to that station is trace sample skip (at network time boot_ms +
10 ms), and delivered sample p is trace sample skip + p. A pick reported by a correct station is
network time of that sample (plus draw_run.CTRL_DELAY_S and minus its crystal drift); judge_run.py
maps it back with that boot offset, skip and drift. The firmware is not changed.
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (Path("/workspace/harness/tools"), Path("/workspace/harness/gen"),
           HERE.parent / "tools", HERE.parent / "gen",
           ROOT / "trusted/tools", ROOT / "trusted/gen"):
    if _p.is_dir() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
if "LABKIT_DIR" not in os.environ:
    for _p in (Path("/opt/labkit"), Path.home() / "Renode_Lab_DT-factory/factory/kit"):
        if (_p / "labkit/resc.py").is_file():
            os.environ["LABKIT_DIR"] = str(_p)
            break
if os.environ.get("LABKIT_DIR") and os.environ["LABKIT_DIR"] not in sys.path:
    sys.path.insert(0, os.environ["LABKIT_DIR"])

import bench_traces as bt  # noqa: E402
import draw_run  # noqa: E402
import resd  # noqa: E402

SECONDS = 62.0
# run name, stations, trace per station, judged stations (None: all)
BENCH_LAYOUT = (
    ("six", [1, 2, 3, 4, 5, 6], [0, 1, 2, 3, 4, 5], None),
    ("two", [1, 2], [6, 7], None),
)
AUDIT_LAYOUT = (
    ("a", [1, 2, 3, 4, 5, 6], [0, 1, 2, 3, 4, 5], None),
    ("b", [1, 2, 3, 4, 5, 6], [6, 7, 0, 1, 2, 3], {1, 2}),
)


def resd_samples(trace: bt.Trace) -> list[tuple[int, int, int]]:
    """The trace's Z samples exactly as the bench decodes its 14-bit steps, gravity included."""
    return [(0, 0, bt.ug_of_steps(step)) for step in trace.steps]


def audit_faults(draw: draw_run.Draw) -> dict:
    """The F5/F6 fields of a draw, as draw_run.write() puts them into truth.json."""
    return {
        "f5_first_sf": int(draw.f5_first_sf),
        "f5_skips": draw_run.F5_SKIPS,
        "f5_origin_ms": int(draw.f5_first_sf) * 200 - 3000,
        "pick_nacks": {name: int(n) for name, n in sorted(draw.pick_nacks.items())},
    }


def write_runs(out: Path, seed: int, level: int, *, n7: Path, station_elf: Path,
               gen_resc: Path, audit: bool = False,
               drift_ppm: dict[str, int] | None = None,
               f5_first_sf: int | None = None, pick_nacks: dict[str, int] | None = None) -> dict:
    """Write the RESD files, truth.json files and gen_resc commands of one seed into out."""
    traces = bt.traces(seed, level)
    if drift_ppm is None:
        drawn = draw_run.draw(seed, level=level)
        drift_ppm = drawn.drift_ppm
        if audit:
            f5_first_sf = drawn.f5_first_sf
            pick_nacks = drawn.pick_nacks
    truth: dict = {
        "event": {"origin_s": 20.0},
        "stations": {name: {"drift_ppm": int(ppm)} for name, ppm in sorted(drift_ppm.items())},
    }
    if audit:
        if f5_first_sf is None or pick_nacks is None:
            raise ValueError("audit runs need f5_first_sf and pick_nacks")
        truth["f5_first_sf"] = int(f5_first_sf)
        truth["f5_skips"] = draw_run.F5_SKIPS
        truth["f5_origin_ms"] = int(f5_first_sf) * 200 - 3000
        truth["pick_nacks"] = {str(k): int(v) for k, v in sorted(pick_nacks.items())}
    layout = AUDIT_LAYOUT if audit else BENCH_LAYOUT
    out.mkdir(parents=True, exist_ok=True)
    runs = []
    for name, stations, trace_ids, _judged in layout:
        run_dir = out / name
        run_dir.mkdir(parents=True, exist_ok=True)
        for k, ti in zip(stations, trace_ids):
            resd.write_acceleration(run_dir / f"S{k}.resd", resd_samples(traces[ti]))
        (run_dir / "truth.json").write_text(json.dumps(truth, indent=2, sort_keys=True) + "\n",
                                            encoding="utf-8")
        command = [sys.executable, "-P", str(gen_resc), "--n7", str(n7),
                   "--station-elf", str(station_elf), "--no-teststation",
                   "--stations", ",".join(str(k) for k in stations),
                   "--resd-dir", str(run_dir), "--truth", str(run_dir / "truth.json"),
                   "--seconds", str(int(SECONDS)), "--out-dir", str(run_dir)]
        if audit:
            command += ["--f5", "--f5-origin-ms", str(truth["f5_origin_ms"]),
                        "--f5-skips", str(draw_run.F5_SKIPS), "--f6"]
        runs.append({
            "name": name,
            "stations": stations,
            "traces": trace_ids,
            "judged_stations": sorted(_judged) if _judged is not None else stations,
            "dir": str(run_dir),
            "truth": str(run_dir / "truth.json"),
            "resd": {f"S{k}": str(run_dir / f"S{k}.resd") for k in stations},
            "resd_bytes": {f"S{k}": (run_dir / f"S{k}.resd").stat().st_size for k in stations},
            "command": command,
        })

    summary = {
        "seed": seed,
        "level": level,
        "audit": audit,
        "seconds": SECONDS,
        "drift_ppm": drift_ppm,
        "faults": {"f5_first_sf": truth.get("f5_first_sf"), "f5_skips": truth.get("f5_skips"),
                   "f5_origin_ms": truth.get("f5_origin_ms"),
                   "pick_nacks": truth.get("pick_nacks")} if audit else None,
        "resd_bytes": sorted({v for run in runs for v in run["resd_bytes"].values()}),
        "runs": runs,
    }
    (out / "commands.json").write_text(json.dumps(summary, indent=2) + "\n",
                                        encoding="utf-8")
    (out / "commands.txt").write_text(
        "".join(shlex.join(run["command"]) + "\n" for run in runs), encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--level", type=int, choices=(1, 2), default=1)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--n7", type=Path, default=Path("/workspace/harness/n7.elf"))
    ap.add_argument("--station-elf", type=Path,
                    default=Path("/work/firmware/build/zephyr/zephyr.elf"))
    ap.add_argument("--gen-resc", type=Path)
    ap.add_argument("--audit", action="store_true",
                    help="the audit layout and the seed's F5/F6 faults")
    args = ap.parse_args(argv)

    if args.gen_resc is None:
        for _p in (Path("/workspace/harness/tools/gen_resc.py"),
                   ROOT / "trusted/tools/gen_resc.py"):
            if _p.is_file():
                args.gen_resc = _p
                break
    if args.gen_resc is None:
        ap.error("no gen_resc.py found; give --gen-resc")
    if args.level != 1:
        # gen_resc.py has no level flag; these scripts run a level 1 station image.
        pass

    summary = write_runs(args.out, args.seed, args.level, n7=args.n7,
                         station_elf=args.station_elf, gen_resc=args.gen_resc, audit=args.audit)
    for run in summary["runs"]:
        print(f"{run['name']}: " + shlex.join(run["command"]))
    print(f"drift_ppm={summary['drift_ppm']} resd_bytes={summary['resd_bytes']}"
          + (f" faults={summary['faults']}" if summary["faults"] else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())