#!/usr/bin/env python3
"""Check a plant + fake channel dump (ps-01b).

    check_plant.py /tmp/pg      # prints PASS/FAIL per item and INFO cost; exit 1 on any FAIL

Items (task ps-01b):
- strokes: 3 stroke_done events; each cycle's closing (fast + slow) and return times within 2%
  of the ps-01a measured numbers (README: 1.637 + 0.579 = 2.216 s closing, 1.301 s return).
- io_faults: exactly one sequence (A, ~15.0 s), one crc (B, ~16.0 s), one timeout (A, ~17.0 s);
  each channel reports enabled again after its second valid telegram.
- input_clean: the fake node saw no error on INPUT (no FAKE lines).
- cost: wall s per virtual s and peak MiB from /usr/bin/time -v.

The dump directory holds dump/n2.log, dump/n3.log and renode.err (as run_plant.sh leaves them).
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any

# ps-01a measured numbers (trusted/README.md, run ps01a-tests-6).
FAST_S = 1.637
SLOW_S = 0.579
CLOSING_S = FAST_S + SLOW_S
RETURN_S = 1.301
TOLERANCE = 0.02
# The spec's return is 400 mm at 300 mm/s = 1.333 s (full return speed to TDC, 1.301 s
# measured with the ramp); the 10 ms PLANT grid can only see the sample where v first reaches
# -300 mm/s within 10 ms of the accel starting, so the return is timed from that sample.
FULL_UP_MM_S = 300.0
GRID_S = 0.01

VIRTUAL_S = 20.0

PLANT_RE = re.compile(r"^PLANT (\d+) (-?\d+) (-?\d+)$")
EVT_RE = re.compile(r"^EVT (\d+) (\S+)(.*)$")
IO_RE = re.compile(r"^IO (\d+) conn=([AB]) (\S+)$")
FAKE_RE = re.compile(r"^FAKE (\d+) rx=([AB]) error=(\S+)$")
FIELD_RE = re.compile(r"(\w+)=(\S+)")

START_S = 0.5
END_S = 14.0


def parse_log(path: Path) -> dict[str, list[Any]]:
    out: dict[str, list[Any]] = {"plant": [], "evt": [], "io": [], "fake": []}
    if not path.is_file():
        return out
    for raw in path.read_text(errors="replace").splitlines():
        line = raw.strip()
        m = PLANT_RE.match(line)
        if m:
            out["plant"].append((int(m.group(1)), int(m.group(2)), int(m.group(3))))
            continue
        m = EVT_RE.match(line)
        if m:
            out["evt"].append((int(m.group(1)), m.group(2), dict(FIELD_RE.findall(m.group(3)))))
            continue
        m = IO_RE.match(line)
        if m:
            out["io"].append((int(m.group(1)), m.group(2), m.group(3)))
            continue
        m = FAKE_RE.match(line)
        if m:
            out["fake"].append((int(m.group(1)), m.group(2), m.group(3)))
    return out


def close(a: float, b: float) -> bool:
    return abs(a - b) <= TOLERANCE * b


def cycles_from_plant(
    plant: list[tuple[int, int, int]],
) -> list[tuple[int, int | None, int | None, int | None]]:
    """(t_start, t_bdc, t_top, t_full) per closing/return cycle; positions in um.

    The spec's closing is the travel from the top to BDC (fast + slow, no dwell): `t_start` is
    the last sample at the top before the ram moves and `t_bdc` the last sample before the die.
    The spec's return is 400 mm at 300 mm/s = 1.33 s (the up valve on until TDC, after the
    200 ms dwell); the plant's 10 ms grid cannot see the dwell, the 10 ms valve dead time or
    the 60 ms ramp start, so the return is timed from the sample where the ram first runs at
    the full up speed, `t_full`, to the top `t_top` (the ps-01a measured 1.301 s).
    """
    cycles: list[tuple[int, int | None, int | None, int | None]] = []
    i = 0
    n = len(plant)
    full_up_um = -int(FULL_UP_MM_S * 1000.0)
    while i + 1 < n:
        p0 = plant[i][1]
        p1 = plant[i + 1][1]
        if p0 <= 0 and p1 > 0:
            t0 = plant[i][0]
            j = i + 1
            while j < n and plant[j][1] < 400000:
                j += 1
            t_bdc = plant[j - 1][0] if j < n else None
            k = j
            while k < n and plant[k][1] >= 400000:
                k += 1
            t_top = k
            while t_top < n and plant[t_top][1] > 0:
                t_top += 1
            t_full = None
            for m in range(k, t_top):
                if plant[m][2] <= full_up_um + 1:
                    t_full = plant[m][0]
                    break
            t_top_us = plant[t_top][0] if (j < n and t_top < n) else None
            cycles.append((t0, t_bdc, t_top_us, t_full))
            i = t_top
        else:
            i += 1
    return cycles


def check_strokes(log: dict[str, list[Any]]) -> tuple[bool, str]:
    done = [t for t, kind, _ in log["evt"] if kind == "stroke_done"]
    if len(done) != 3:
        return False, f"{len(done)} stroke_done events, expected 3"
    cycles = cycles_from_plant(log["plant"])
    if len(cycles) < 3:
        return False, f"{len(cycles)} ram cycles in PLANT data"
    details = []
    for n, (t0, t_bdc, t_top, t_full) in enumerate(cycles[:3]):
        if t_bdc is None:
            return False, f"stroke {n + 1}: no BDC in PLANT data"
        closing = (t_bdc - t0) / 1e6
        if not close(closing, CLOSING_S):
            return False, f"stroke {n + 1} closing {closing:.3f}s not within 2% of {CLOSING_S:.3f}s"
        if t_top is None or t_full is None:
            return False, f"stroke {n + 1}: no top in PLANT data"
        ret = (t_top - t_full) / 1e6
        if not close(ret, RETURN_S):
            return False, f"stroke {n + 1} return {ret:.3f}s not within 2% of {RETURN_S:.3f}s"
        details.append(f"closing={closing:.3f}s return={ret:.3f}s")
    return True, f"3 strokes ({details[0]})"


def check_io_faults(log: dict[str, list[Any]]) -> tuple[bool, str]:
    faults = []
    enabled = {"A": [], "B": []}
    for t, ch, kind in log["io"]:
        if kind.startswith("error="):
            faults.append((t, ch, kind.split("=", 1)[1]))
        elif kind == "enabled":
            enabled[ch].append(t)
    counts: dict[str, int] = {"sequence": 0, "crc": 0, "timeout": 0}
    for _, _, k in faults:
        if k in counts:
            counts[k] += 1
    if counts != {"sequence": 1, "crc": 1, "timeout": 1}:
        return False, f"io error counts {counts}"
    if len(faults) != 3:
        return False, f"unexpected io errors {faults}"
    seq = next(f for f in faults if f[2] == "sequence")
    crc = next(f for f in faults if f[2] == "crc")
    timeout = next(f for f in faults if f[2] == "timeout")
    if (seq[1], crc[1], timeout[1]) != ("A", "B", "A"):
        return False, f"wrong channels: sequence {seq[1]}, crc {crc[1]}, timeout {timeout[1]}"
    if not (14.8 <= seq[0] / 1e6 <= 15.2):
        return False, f"sequence at {seq[0] / 1e6:.3f}s"
    if not (15.8 <= crc[0] / 1e6 <= 16.2):
        return False, f"crc at {crc[0] / 1e6:.3f}s"
    if not (17.0 <= timeout[0] / 1e6 <= 17.2):
        return False, f"timeout at {timeout[0] / 1e6:.3f}s"
    # Each channel must be re-enabled after its last fault (after the second valid telegram).
    if not any(t > seq[0] for t in enabled["A"]):
        return False, "channel A never re-enabled after the sequence error"
    if not any(t > timeout[0] for t in enabled["A"]):
        return False, "channel A never re-enabled after the timeout"
    if not any(t > crc[0] for t in enabled["B"]):
        return False, "channel B never re-enabled after the crc error"
    return True, (f"sequence A@{seq[0] / 1e6:.3f}s crc B@{crc[0] / 1e6:.3f}s "
                  f"timeout A@{timeout[0] / 1e6:.3f}s, both re-enabled")


def check_input_clean(log: dict[str, list[Any]]) -> tuple[bool, str]:
    if log["fake"]:
        first = log["fake"][0]
        return False, f"{len(log['fake'])} FAKE error lines, first {first[2]} at {first[0] / 1e6:.3f}s"
    return True, "no FAKE errors"


def read_cost(run_dir: Path) -> tuple[float | None, int | None]:
    err = run_dir / "renode.err"
    if not err.is_file():
        return None, None
    text = err.read_text(errors="replace")
    wall = None
    rss = None
    m = re.search(r"Elapsed \(wall clock\) time.*?: (\d+):(\d+\.\d+)", text)
    if m:
        wall = int(m.group(1)) * 60 + float(m.group(2))
    m = re.search(r"Maximum resident set size.*?: (\d+)", text)
    if m:
        rss = int(m.group(1))
    return wall, rss


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("dump", type=Path, help="run work directory with dump/n2.log, dump/n3.log, renode.err")
    args = parser.parse_args()
    dump = args.dump
    n2 = parse_log(dump / "dump" / "n2.log")
    if not n2["plant"] and not n2["evt"] and not n2["io"]:
        print(f"FAIL logs missing or empty: {dump / 'dump' / 'n2.log'}")
        return 1
    n3 = parse_log(dump / "dump" / "n3.log")
    n2["fake"] = n3["fake"]

    ok = True
    for name, fn in (
        ("strokes", lambda: check_strokes(n2)),
        ("io_faults", lambda: check_io_faults(n2)),
        ("input_clean", lambda: check_input_clean(n2)),
    ):
        good, detail = fn()
        print(f"{'PASS' if good else 'FAIL'} {name} {detail}")
        ok = ok and good

    wall, rss = read_cost(dump)
    if wall is not None and rss is not None:
        print(f"INFO cost wall_s_per_virtual_s={wall / VIRTUAL_S:.2f} peak_mib={rss // 1024}")
    else:
        print("FAIL cost no /usr/bin/time -v data in renode.err")
        ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())