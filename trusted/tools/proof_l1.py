#!/usr/bin/env python3
"""Judge level 1 twin runs and set them against the host model on the same seeds.

    python3 trusted/tools/proof_l1.py RUNDIR ...

A RUNDIR is named l1-s<seed> and holds that run's oven.log and plan.txt. One row a run: each
check, the worst values of the run, and the stamp errors: step intervals of one release with no
other line between them, of which `short` are under 25 us (two lines at one time, or a line a
step early) and `long` 75 to 125 us (the interval after such a line).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate  # noqa: E402  (puts trusted/model on sys.path)
import cage  # noqa: E402

# measure, limit
COLUMNS = [("early_us", cage.EARLY_US), ("latency_us", cage.IDLE_US),
           ("release0_idle_us", cage.IDLE_US), ("deadline_ratio", 1.0), ("lower_steps", cage.LOWER_STEPS)]


def stamps(lines):
    total = short = long = 0
    last = None
    for line in lines:
        f = line.split()
        here = (int(f[0]), f[2], f[3], int(f[4])) if f[1] == "S" else None
        if here and last and here[1:3] == last[1:3] and here[3] == last[3] + 1:
            d = here[0] - last[0]
            total += 1
            short += d < 25
            long += 75 <= d <= 125
        last = here
    return total, short, long


def main(argv=None) -> int:
    runs = [Path(x) for x in (sys.argv[1:] if argv is None else argv)]
    runs.sort(key=lambda p: int(p.name.split("-s")[1]))
    names = [c for c, _ in COLUMNS]
    print("seed " + " ".join(cage.L1_CHECKS) + " | " + " ".join(names) + " | intervals short long | seconds")
    worst, host = {}, {}
    for run in runs:
        seed = int(run.name.split("-s")[1])
        plan = validate.read_plan(run / "plan.txt")
        got = validate.judge(run / "oven.log", plan)
        total, short, long = stamps((run / "oven.log").read_text().splitlines())
        m = got["measures"]
        for name in names:
            m.setdefault(name, 0)                 # a measure that never occurs is not written
            worst[name] = max(worst.get(name, (m[name], seed)), (m[name], seed))
        drawn = cage.draw(seed, 1)
        _, model = cage.evaluate(cage.simulate(drawn), drawn)
        for name in names:
            v = model.get(name, 0)
            host[name] = max(host.get(name, (v, seed)), (v, seed))
        print(f"{seed:4d} " + " ".join(got["checks"].values()) + " | "
              + " ".join(f"{m.get(n, float('nan')):.3f}" if n == "deadline_ratio" else str(m.get(n)) for n in names)
              + f" | {total} {short} {long} | {sum(got.get('seconds', {}).values()):.2f}")
    print("\nworst of the twin and of the host model on the same seeds")
    for name, limit in COLUMNS:
        (t, ts), (h, hs) = worst[name], host[name]
        print(f"{name:18s} twin {t:10.3f} (seed {ts}) host {h:10.3f} (seed {hs}) limit {limit} "
              f"margin {100 * (limit - t) / limit:.1f} %")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
