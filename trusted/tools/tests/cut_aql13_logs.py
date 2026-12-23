#!/usr/bin/env python3
"""Cut the two aql12 evidence logs down to the excerpts the aql13 Part A tests use."""

import re
import sys
from pathlib import Path

SOURCE = Path.home() / "lab-runs/aql12"
DEST = Path(__file__).resolve().parent
T = re.compile(r" t=(\d+)")


def cut(run: str, lo: int, hi: int, out: str) -> None:
    target = DEST / out
    target.mkdir(exist_ok=True)
    for unit in range(1, 6):
        lines = []
        for raw in (SOURCE / run / "output/output/logs" / f"n{unit}.log").read_text().splitlines():
            if " BOOT " in raw:
                lines.append(raw)
                continue
            match = T.search(raw)
            if match and lo <= int(match.group(1)) <= hi:
                lines.append(raw)
        (target / f"n{unit}.log").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    cut("aql12-dose_wrong_target", 24_900_000, 25_200_000, "aql13_crc_burst")
    cut("aql12-level_no_hysteresis", 8_900_000, 9_600_000, "aql13_f2_boundary")
    print("wrote fixtures under", DEST)