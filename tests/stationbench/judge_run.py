#!/usr/bin/env python3
"""Judge the station-bench picks of one seed from n7's logs against the detector bench's answer.

    python3 tests/stationbench/judge_run.py --seed 1 --level 1 ROOT

ROOT holds the two station-bench runs of make_run.py: six/ (S1..S6 carry traces 0..5) and two/
(S1, S2 carry traces 6, 7). The pick line in six/n7.log or two/n7.log is

    N7 t=<us> rx type=PICK src=<k> seq=<n> len=13 crc=ok slot=<k> off_us=.. air_us=.. pick_t_us=<us> ...

where pick_t_us is the pick in network time (the station's qn_sync_net_now() of its pick sample,
100 us units; n7 multiplies the PICK payload by 100). It is converted to the trace's own sample
index using the station's boot offset and accel_skip() and its drawn crystal drift (truth.json):

    skip = accel_skip(BOOT_OFFSET_MS[k]) = BOOT_OFFSET_MS[k] // 10 + 1
    index = BOOT_OFFSET_MS[k] // 10
            + (pick_t_us - BOOT_OFFSET_MS[k] * 1000 - CTRL_DELAY_US) / (10000 * (1 - ppm * 1e-6))

QnAccel's Skip makes delivered sample p of station k trace sample skip + p; the reported pick is
the network time of that sample (plus CTRL_DELAY_S and minus the crystal drift). Without that
correction a station that boots late (S2 at 1.2 s) looks 120 samples early; with it all stations
are on the trace's sample axis. The picks are judged by bench.judge() with the bench's own
PICK_TOL_SAMPLES (10 samples = 100 ms). Prints per trace right or wrong with expected and got;
exits 0 only when all 8 traces are right.
"""
from __future__ import annotations

import argparse
import json
import os
import re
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

import bench  # noqa: E402
import bench_traces as bt  # noqa: E402
import draw_run  # noqa: E402
import gen_resc  # noqa: E402

PICK_RE = re.compile(
    r"^N7 t=\d+ rx type=PICK src=(\d+) .*? crc=(ok|bad) .*? pick_t_us=(\d+)")
CTRL_DELAY_US = round(draw_run.CTRL_DELAY_S * 1_000_000)


def picks_of(n7_log: Path) -> dict[int, list[int]]:
    """Intact PICK pick_t_us values per station (duplicates of a retransmission collapse)."""
    out: dict[int, set[int]] = {}
    if not n7_log.is_file():
        return {}
    for raw in n7_log.read_text(errors="replace").splitlines():
        m = PICK_RE.match(raw.strip())
        if not m or m.group(2) != "ok":
            continue
        out.setdefault(int(m.group(1)), set()).add(int(m.group(3)))
    return {src: sorted(times) for src, times in out.items()}


def to_trace_index(pick_us: int, station: int, ppm: int) -> int:
    boot_ms = gen_resc.BOOT_OFFSET_MS[station]
    skip = gen_resc.accel_skip(boot_ms)
    assert skip == boot_ms // 10 + 1
    p = (pick_us - boot_ms * 1000 - CTRL_DELAY_US) / (10000.0 * (1.0 - ppm * 1e-6))
    return int(round(boot_ms // 10 + p))


def judge(root: Path, seed: int, level: int) -> int:
    traces = bt.traces(seed, level)
    got: dict[int, list[int]] = {t.index: [] for t in traces}
    raw: dict[int, list[int]] = {}
    for run_name, stations, trace_ids in (
            ("six", [1, 2, 3, 4, 5, 6], [0, 1, 2, 3, 4, 5]),
            ("two", [1, 2], [6, 7])):
        run_dir = root / run_name
        truth = {}
        if (run_dir / "truth.json").is_file():
            truth = json.loads((run_dir / "truth.json").read_text(encoding="utf-8"))
        picks = picks_of(run_dir / "n7.log")
        for k, ti in zip(stations, trace_ids):
            ppm = int(truth.get("stations", {}).get(f"S{k}", {}).get("drift_ppm", 0))
            raw[ti] = picks.get(k, [])
            got[ti] = [to_trace_index(pu, k, ppm) for pu in raw[ti]]

    lines = []
    for t in traces:
        picks = got[t.index]
        lines.append(f"BENCH trace={t.index} picks=" +
                     ("none" if not picks else ",".join(map(str, picks))))
    lines.append(f"BENCH done traces={len(traces)}")
    text = "\n".join(lines) + "\n"
    ok, detail = bench.judge(text, traces)
    right = 0
    wrong = []
    for t in traces:
        want, have = list(t.picks), got[t.index]
        this_ok = (len(want) == len(have)
                   and all(abs(a - b) <= bench.PICK_TOL_SAMPLES for a, b in zip(have, want)))
        right += this_ok
        if not this_ok:
            wrong.append((t, want, have))
    print(f"seed {seed} level {level}: traces right {right} of {len(traces)}; "
          f"bench.judge {'PASS' if ok else 'FAIL'} {detail}")
    for t, want, have in wrong:
        print(f"  wrong trace {t.index} ({t.kind}"
              f"{' ' + t.disturbance if t.disturbance else ''}): "
              f"expected {want or 'none'} got {have or 'none'} "
              f"(pick_t_us {raw.get(t.index, []) or 'none'})")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--level", type=int, choices=(1, 2), default=1)
    ap.add_argument("root", type=Path)
    ap.add_argument("--label", default="")
    args = ap.parse_args(argv)
    if args.label:
        print(f"tree {args.label}")
    return judge(args.root, args.seed, args.level)


if __name__ == "__main__":
    raise SystemExit(main())