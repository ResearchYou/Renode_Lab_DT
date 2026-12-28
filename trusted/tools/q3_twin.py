#!/usr/bin/env python3
"""Q3: the twin's `commands_read_every_100ms` rows at level 1: per seed each stop's latency and
the failed checks.

    q3_twin.py OUT [--label commands_read_every_100ms]

OUT is a lab batch output directory with --full-output (output/batch/<label>@s<seed>/output/).
One line a seed: seed, each stop's command time, bridge-off time and latency in us, which stop
is late (> 20 000 us), the failed checks.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import judge  # noqa: E402
import motor  # noqa: E402


def off_after(rows, t):
    for tr, k, mk, *_ in rows:
        if tr >= t and k == "B" and mk == 0:
            return tr
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--label", default="commands_read_every_100ms")
    a = ap.parse_args(argv)
    bad = 0
    for d in sorted((a.out / "output" / "batch").glob(a.label + "@s*")):
        seed = int(d.name.rsplit("@s", 1)[1])
        sub = d / "output"
        plan = (sub / "plan.txt").read_text(encoding="ascii").splitlines()
        lines = judge.read_log(sub / "motor.log")
        res, miss, verdict = judge.judge(lines, plan, 1)
        cmds = [(t, x) for t, k, x, _ in motor.read_plan(plan)[0] if k == "cmd"]
        stops = [t for t, x in cmds if x == 0]
        rows = []
        for line in lines:
            w = line.split()
            if len(w) > 1 and w[1] == "B":
                rows.append((int(w[0]), "B", int(w[2])))
            elif len(w) > 1 and w[1] == "C":
                rows.append((int(w[0]), "C", w[2], w[3] if len(w) > 3 else "0"))
        parts = []
        late = []
        for i, t in enumerate(stops):
            off = off_after(rows, t)
            lat = None if off is None else off - t
            parts.append(f"stop{i + 1} cmd={t} off={off} late_us={lat}")
            if lat is None or lat > motor.STOP_US:
                late.append(f"stop{i + 1}")
        failed = judge.failed(res)
        if not failed or "stop" not in failed:
            bad += 1
        print(f"seed {seed}: {'; '.join(parts)}; late={','.join(late) or '-'}; "
              f"verdict={verdict} failed={' '.join(failed) or '-'}")
    print(f"Q3 twin: {bad} seed(s) not failing stop")
    return 0


if __name__ == "__main__":
    sys.exit(main())