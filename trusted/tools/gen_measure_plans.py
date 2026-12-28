#!/usr/bin/env python3
"""Plans of step 1's measurements: no ring, the model sends frames by the clock.

    gen_measure_plans.py DIR
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import bus  # noqa: E402
from gen_plan import write  # noqa: E402

TS, FROM = 3, 5


def base(events, end):
    return {"level": 1, "seed": 1, "ts": TS, "ns": FROM, "masters": [], "think": {}, "phase": 0,
            "measure": True, "events": events, "end": end}


def polls(n, first=200_000, step=5_000, seed=1):
    """n polls for the node, each at a drawn instant inside the harness's tick."""
    r = random.Random(seed)
    frame = bus.build(bus.PFM, TS, FROM).hex()
    events = [{"t": first + i * step + r.randrange(500), "kind": "raw", "who": FROM, "hex": frame}
              for i in range(n)]
    return base(events, first + n * step + 200_000)


def reports(n):
    events = [{"t": 0, "kind": "out", "dst": 255, "data": [0x10, i, i]} for i in range(n)]
    return base(events, 3_000_000)


def main(out):
    out = Path(out)
    write(polls(1000), out / "polls")
    write(base([], 32_000_000), out / "reads")
    write(reports(100), out / "outbox")


if __name__ == "__main__":
    main(sys.argv[1])
