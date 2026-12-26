#!/usr/bin/env python3
"""Judge the station-bench picks of one seed from n7's logs against the detector bench's answer.

    python3 trusted/stationbench/judge_run.py --seed 1 --level 1 ROOT

ROOT holds the two runs of make_run.py: for the measuring layout six/ (S1..S6 carry traces 0..5)
and two/ (S1, S2 carry traces 6, 7); for the audit layout a/ (S1..S6 carry traces 0..5) and b/
(S1, S2 carry traces 6, 7 and are judged; S3..S6 repeat traces 0..3 and are not judged). The pick
line in n7.log is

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
are on the trace's sample axis. The picks are judged per trace against the specified detector's
answer with bench.PICK_TOL_SAMPLES (10 samples = 100 ms), and the whole output by bench.judge().
Prints per trace right or wrong with expected and got; exits 0 only when all 8 traces are right.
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

import bench  # noqa: E402
import bench_traces as bt  # noqa: E402
import draw_run  # noqa: E402
import gen_resc  # noqa: E402

PICK_RE = re.compile(
    r"^N7 t=\d+ rx type=PICK src=(\d+) .*? crc=(ok|bad) .*? pick_t_us=(\d+)")
CTRL_DELAY_US = round(draw_run.CTRL_DELAY_S * 1_000_000)
# run name, stations, trace per station, judged stations (None: all)
BENCH_LAYOUT = (
    ("six", [1, 2, 3, 4, 5, 6], [0, 1, 2, 3, 4, 5], None),
    ("two", [1, 2], [6, 7], None),
)
AUDIT_LAYOUT = (
    ("a", [1, 2, 3, 4, 5, 6], [0, 1, 2, 3, 4, 5], None),
    ("b", [1, 2, 3, 4, 5, 6], [6, 7, 0, 1, 2, 3], {1, 2}),
)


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


def judge_result(root: Path, seed: int, level: int, layout: str = "bench") -> dict:
    """The per-trace verdict, the bench.judge verdict and the wrong traces of one seed."""
    traces = bt.traces(seed, level)
    got: dict[int, list[int]] = {t.index: [] for t in traces}
    raw: dict[int, list[int]] = {t.index: [] for t in traces}
    judged_traces: set[int] = set()
    layout_runs = AUDIT_LAYOUT if layout == "audit" else BENCH_LAYOUT
    for run_name, stations, trace_ids, judged in layout_runs:
        run_dir = root / run_name
        truth = {}
        if (run_dir / "truth.json").is_file():
            truth = json.loads((run_dir / "truth.json").read_text(encoding="utf-8"))
        picks = picks_of(run_dir / "n7.log")
        for k, ti in zip(stations, trace_ids):
            if judged is not None and k not in judged:
                continue
            judged_traces.add(ti)
            ppm = int(truth.get("stations", {}).get(f"S{k}", {}).get("drift_ppm", 0))
            raw[ti] = picks.get(k, [])
            got[ti] = [to_trace_index(pu, k, ppm) for pu in raw[ti]]
    missing = [t.index for t in traces if t.index not in judged_traces]
    if missing:
        raise ValueError(f"layout {layout} did not assign traces {missing}")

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
            wrong.append({"trace": t.index, "kind": t.kind, "disturbance": t.disturbance,
                          "expected": want, "got": have, "pick_t_us": raw.get(t.index, [])})
    return {
        "ok": ok, "detail": detail, "right": right, "total": len(traces),
        "wrong": wrong, "lines": lines, "trace_picks": got, "raw_picks": raw,
    }


def judge(root: Path, seed: int, level: int, layout: str = "bench") -> int:
    res = judge_result(root, seed, level, layout)
    print(f"seed {seed} level {level}: traces right {res['right']} of {res['total']}; "
          f"bench.judge {'PASS' if res['ok'] else 'FAIL'} {res['detail']}")
    for item in res["wrong"]:
        want, have = item["expected"], item["got"]
        print(f"  wrong trace {item['trace']} ({item['kind']}"
              f"{' ' + item['disturbance'] if item['disturbance'] else ''}): "
              f"expected {want or 'none'} got {have or 'none'} "
              f"(pick_t_us {item['pick_t_us'] or 'none'})")
    return 0 if res["ok"] else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--level", type=int, choices=(1, 2), default=1)
    ap.add_argument("--layout", choices=("bench", "audit"), default="bench")
    ap.add_argument("root", type=Path)
    ap.add_argument("--label", default="")
    args = ap.parse_args(argv)
    if args.label:
        print(f"tree {args.label}")
    return judge(args.root, args.seed, args.level, args.layout)


if __name__ == "__main__":
    raise SystemExit(main())