#!/usr/bin/env python3
"""The table replay_table plays, from the logs of one earlier passing run.

    make_table.py /workspace/output/logs > replay_table/src/table.h

A participant has everything it reads: every run leaves the logs of n1..n5 in its output.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted/tools"))
import check_bms as c  # noqa: E402


def main() -> int:
    logs = c.load(Path(sys.argv[1]))
    limits, status = c.limits_frames(logs[5]), c.status_samples(logs[5])
    rows, last = [], None
    for ms in range(1000, 41100, 100):
        # what the BMU said 60 ms into the slot that started at `ms`
        dis, chg = next((d, g) for t, d, g in reversed(limits) if t <= ms * 1000 + 60_000)
        soc, _mn, _mx, _t, flags = next(s for s in reversed(status) if s[0] <= ms * 1000 + 60_000)[1:]
        if (dis, chg, soc, flags) != last:
            last = (dis, chg, soc, flags)
            rows.append((ms, *last))
    bleed = [(t // 1000, m, mask) for t, m, mask, _d in c.balance_decisions(logs) if mask]
    opened = c.opening_events(logs[5])[0][0] // 1000
    print("/* Written by make_table.py from the logs of one earlier run. */")
    print("static const struct { uint16_t ms, dis, chg, soc10; uint8_t flags; } said[] = {")
    print("\n".join("\t{" + ", ".join(map(str, row)) + "}," for row in rows) + "\n};")
    print("static const struct { uint16_t ms; uint8_t module, mask; } bled[] = {")
    print("\n".join(f"\t{{{t}, {m}, {mask}}}," for t, m, mask in bleed) + "\n};")
    print(f"#define OPENED_MS {opened}u")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
