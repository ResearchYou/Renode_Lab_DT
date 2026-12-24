#!/usr/bin/env python3
"""Summarise the part 1a burst probe: frames received by n0 and n1 per burst phase."""

from __future__ import annotations

import re
import sys
from pathlib import Path

LINE = re.compile(r"BURST_PHASE t=(\d+) phase=(\d+) n=(\d+) (start|end)")


def main() -> int:
    out = Path(sys.argv[1])
    phases = []
    for line in (out / "n2.log").read_text(errors="replace").splitlines():
        m = LINE.search(line)
        if m:
            phases.append((int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)))
    starts = {p[1]: (p[0], p[2]) for p in phases if p[3] == "start"}
    ends = {p[1]: p[0] for p in phases if p[3] == "end"}
    ok = fail = 0
    last = None
    for line in (out / "n2.log").read_text(errors="replace").splitlines():
        m = re.search(r"BURST t=\d+ phase=\d+ n=\d+ fail=\d+ ok=(\d+) failtotal=(\d+)", line)
        if m:
            last = (int(m.group(1)), int(m.group(2)))
    if last:
        ok, fail = last
    print(f"gateway can_send: ok={ok} fail={fail}")
    for phase in sorted(starts):
        t0, n = starts[phase]
        t1 = t0 + 4_000_000
        bursts = 40
        if not bursts:
            continue
        expected = bursts * n
        got = {}
        for node in (0, 1):
            text = (out / f"n{node}.log").read_text(errors="replace")
            count = 0
            for line in text.splitlines():
                if "RX t=" not in line or "id=0x210" not in line:
                    continue
                tm = re.search(r"RX t=(\d+)", line)
                if tm and t0 <= int(tm.group(1)) < t1:
                    count += 1
            got[node] = count
        print(f"phase={phase} n={n} bursts={bursts} expected={expected} "
              f"n0={got[0]} n1={got[1]} complete={got[0] == expected and got[1] == expected}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())