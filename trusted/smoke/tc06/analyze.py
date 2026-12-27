#!/usr/bin/env python3
"""tc06: the MARK records of a diagnostic run (src/sched.c) against the step lines.

    python3 trusted/smoke/tc06/analyze.py RUNDIR ...

charged - ran: execution_cycles - base of a release at its end or cut, in us, less the time the
job's own lines cover (a run of its B, S and SPIN lines without another job's line, from the
first to the last, plus one step when it opens with S). Tick interval: the cycle counter between
two tick records, less one tick (84000 cycles at 168 MHz).
"""
from __future__ import annotations

import statistics
import sys
from pathlib import Path

CYC_PER_US, TICK, STEP = 168, 84000, 50


def read(path: Path):
    releases, ticks, pend = [], [], None
    ran, run, now_n = {}, None, {}
    stopped = []

    def close():
        nonlocal run
        if run:
            j, first, last, opens_s = run
            key = (j, now_n[j])
            ran[key] = ran.get(key, 0) + last - first + (STEP if opens_s else 0)
            run = None

    for line in path.read_text().splitlines():
        f = line.split()
        t, ev = int(f[0]), f[1]
        if ev in ("B", "S", "SPIN"):
            j, n = int(f[2]), int(f[3])
            first = int(f[5]) if ev == "SPIN" else t
            if run and (run[0] != j or now_n[j] != n):
                close()
            now_n[j] = n
            if run:
                run[2] = t
            else:
                run = [j, first, t, ev != "B"]
        elif ev == "BLOCK":
            close()
        elif ev == "MARK":
            v = int(f[2])
            if pend is None:
                pend = (t, v, line)
                continue
            (t0, tag, first_line), pend = pend, None
            if tag >> 24 == 0xF1:
                ticks.append((t0, v, tag, first_line, line))
                if tag & 0x100:
                    stopped.append((first_line, line))
            elif tag >> 24 == 0xF2:
                j = tag & 0xFF
                if run and run[0] == j:
                    close()
                releases.append((j, now_n[j], bool(tag & 0x100), v, ran.pop((j, now_n[j]), 0), line))
            else:
                raise SystemExit(f"{path}: out of step at {line}")
    return releases, ticks, stopped


def main(argv) -> int:
    total_d, total_off, n_stopped, n_ticks, total_exact = [], [], 0, 0, 0
    for arg in argv:
        releases, ticks, stopped = read(Path(arg) / "oven.log")
        d = [round(v / CYC_PER_US) - r for _, _, _, v, r, _ in releases]
        off = [(ticks[i][1] - ticks[i - 1][1] - TICK, ticks[i]) for i in range(1, len(ticks))]
        # a whole tick or more: more than half a tick from one tick
        big = [x for x in off if abs(x[0]) > TICK // 2]
        exact = [x for x in off if x[0] != 0]
        total_exact += len(exact)
        total_d += d
        total_off += [x[0] for x in off]
        n_stopped += len(stopped)
        n_ticks += len(ticks)
        name = Path(arg).name
        print(f"{name}: releases {len(d)} charged-ran us min {min(d)} med {statistics.median(d)} max {max(d)} "
              f"above250 {sum(x > 250 for x in d)} | ticks {len(ticks)} advance-84000 min {min(x[0] for x in off)} "
              f"max {max(x[0] for x in off)} off_by_half_tick {len(big)} | accounting_stopped_at_tick {len(stopped)}")
        for (j, n, cut, v, r, line) in [x for x, e in zip(releases, d) if e > 250][:3]:
            print(f"  EXTRA job {j} release {n} cut={int(cut)} charged_cyc {v} ran_us {r} | {line}")
        for x, tick in exact[:3] if name.endswith("s14") else []:
            print(f"  NOT-ONE-TICK {x} | {tick[3]} | {tick[4]}")
        for x, tick in big[:3]:
            print(f"  TICK advance-84000 {x} | {tick[3]} | {tick[4]}")
        for a, b in stopped[:3]:
            print(f"  STOPPED {a} | {b}")
    print(f"ALL releases {len(total_d)} charged-ran us min {min(total_d)} med {statistics.median(total_d)} "
          f"max {max(total_d)} above250 {sum(x > 250 for x in total_d)} | tick intervals {len(total_off)} "
          f"min {min(total_off)} max {max(total_off)} not_84000 {total_exact} off_by_half_tick {sum(abs(x) > TICK // 2 for x in total_off)} "
          f"| ticks {n_ticks} accounting_stopped_at_tick {n_stopped}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
