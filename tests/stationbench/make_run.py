#!/usr/bin/env python3
"""Station-bench stimulus for one seed: the eight detector-bench traces as RESD streams and the two
gen_resc.py command lines that run them on the station firmware.

    python3 tests/stationbench/make_run.py --seed 1 --level 1 --out DIR

Trace 0..5 become S1..S6 of the six-station run (DIR/six/S1.resd .. S6.resd); traces 6 and 7
become S1 and S2 of the two-station run (DIR/two/S1.resd, S2.resd). Each RESD is 60 s at 100 Hz:
(0, 0, ug_of_steps(step)) with bench_traces.ug_of_steps(), the micro-g value the bench loop
decodes every 14-bit step to, gravity included in the trace's Z.

The station-bench runs n7 plus the stations for 62 virtual s, every station running the firmware
under test (--station-elf, --no-teststation), with no fault flags (no F4, F5, F6, F7). The
stations' crystals drift as a network run draws them (draw_run.draw(seed, level).drift_ppm),
written into each run's truth.json so gen_resc.py sets the NVIC frequency from it.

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
import gen_resc  # noqa: E402
import resd  # noqa: E402

SECONDS = 62.0


def resd_samples(trace: bt.Trace) -> list[tuple[int, int, int]]:
    """The trace's Z samples exactly as the bench decodes its 14-bit steps, gravity included."""
    return [(0, 0, bt.ug_of_steps(step)) for step in trace.steps]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--level", type=int, choices=(1, 2), default=1)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--n7", type=Path, default=Path("/workspace/harness/n7.elf"))
    ap.add_argument("--station-elf", type=Path,
                    default=Path("/work/firmware/build/zephyr/zephyr.elf"))
    ap.add_argument("--gen-resc", type=Path)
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

    traces = bt.traces(args.seed, args.level)
    drift = draw_run.draw(args.seed, level=args.level).drift_ppm
    truth = {
        "event": {"origin_s": 20.0},
        "stations": {name: {"drift_ppm": int(ppm)} for name, ppm in sorted(drift.items())},
    }
    runs = []
    for name, stations, trace_ids in (
            ("six", [1, 2, 3, 4, 5, 6], [0, 1, 2, 3, 4, 5]),
            ("two", [1, 2], [6, 7])):
        run_dir = args.out / name
        run_dir.mkdir(parents=True, exist_ok=True)
        for k, ti in zip(stations, trace_ids):
            resd.write_acceleration(run_dir / f"S{k}.resd", resd_samples(traces[ti]))
        (run_dir / "truth.json").write_text(json.dumps(truth, indent=2, sort_keys=True) + "\n",
                                            encoding="utf-8")
        command = ["python3", str(args.gen_resc), "--n7", str(args.n7),
                   "--station-elf", str(args.station_elf), "--no-teststation",
                   "--stations", ",".join(str(k) for k in stations),
                   "--resd-dir", str(run_dir), "--truth", str(run_dir / "truth.json"),
                   "--seconds", str(int(SECONDS)), "--out-dir", str(run_dir)]
        runs.append({
            "name": name,
            "stations": stations,
            "traces": trace_ids,
            "dir": str(run_dir),
            "truth": str(run_dir / "truth.json"),
            "resd": {f"S{k}": str(run_dir / f"S{k}.resd") for k in stations},
            "resd_bytes": {f"S{k}": (run_dir / f"S{k}.resd").stat().st_size for k in stations},
            "command": command,
        })

    summary = {
        "seed": args.seed,
        "level": args.level,
        "seconds": SECONDS,
        "drift_ppm": drift,
        "resd_bytes": sorted({v for run in runs for v in run["resd_bytes"].values()}),
        "runs": runs,
    }
    (args.out / "commands.json").write_text(json.dumps(summary, indent=2) + "\n",
                                            encoding="utf-8")
    (args.out / "commands.txt").write_text(
        "".join(shlex.join(run["command"]) + "\n" for run in runs), encoding="utf-8")
    for run in runs:
        print(f"{run['name']}: " + shlex.join(run["command"]))
    print(f"drift_ppm={drift} resd_bytes={summary['resd_bytes']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())