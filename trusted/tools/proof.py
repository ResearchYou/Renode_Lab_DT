#!/usr/bin/env python3
"""The reference proof of one level from a pod's output: every run s<seed> judged, the worst
value of each measured quantity with its seed and margin, and the pair compared.

    proof.py OUTPUT_DIR --level L
"""
from __future__ import annotations

import argparse
from pathlib import Path

import judge
from judge import meter


def limits(level: int):
    """(measurement, name, limit)."""
    out = [("answer_lat", "answer latency, us", meter.ANSWER_DEADLINE_US),
           ("grid_late", "read after its grid instant, us", meter.GRID_LATE_US),
           ("grid_early", "read before its grid instant, us", meter.GRID_EARLY_US),
           ("idle", "quiet windows, instr/s",
            meter.IDLE_L1_INSTR_S if level == 1 else meter.IDLE_L2_INSTR_S),
           ("busiest", "busiest 100 ms, instr", meter.CAP_INSTR)]
    if level == 2:
        out.append(("edge_cost", "instructions a pulse", meter.EDGE_LIMIT_INSTR))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    ap.add_argument("--level", type=int, required=True, choices=(1, 2))
    a = ap.parse_args(argv)
    passed, total, worst = 0, 0, {}
    for run in sorted(a.output.glob("s[0-9]*"), key=lambda p: int(p.name[1:])):
        seed = int(run.name[1:])
        plan = judge.plan_from_text((run / "plan.txt").read_text(encoding="ascii"))
        verdicts, m = judge.judge((run / "peer.log").read_text(encoding="ascii").splitlines(), plan)
        total += 1
        bad = {c: v for c, v in verdicts.items() if v[0] != "pass"}
        passed += not bad
        for check, (result, reason) in bad.items():
            print(f"seed {seed}: {check} {result}: {reason}")
        for key, value in m.items():
            if key not in worst or value > worst[key][0]:
                worst[key] = (value, seed)
    print(f"level {a.level}: {passed} of {total} runs pass every check")
    print("| quantity | limit | worst | seed | margin |\n|---|---:|---:|---:|---:|")
    for key, name, limit in limits(a.level):
        value, seed = worst[key]
        print(f"| {name} | {limit} | {value:.0f} | {seed} | {100 * (1 - value / limit):.1f} % |")
    pair = [a.output / p / "peer.log" for p in ("pair_a", "pair_b")]
    if all(p.is_file() for p in pair):
        same = pair[0].read_bytes() == pair[1].read_bytes()
        print(f"pair: peer.log {'identical' if same else 'DIFFERENT'}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
