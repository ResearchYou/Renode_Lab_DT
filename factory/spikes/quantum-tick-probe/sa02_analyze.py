#!/usr/bin/env python3
"""sa02: one line per machine of a run with drawn SysTick errors.

  sa02_analyze.py DIR a:b:c:d

Pin 0 toggles every 20 ticks (10 ms of own time): edge k is own time k * 10 ms at true time t_k.
  meas:  rate of own time against true time, ppm (least squares over all edges)
  own:   own time at the last edge / true time of it
  late:  t_k - k*10000 us (against true time), min/median/max
  res:   t_k - k*10000/(1+drawn) us (against the drawn SysTick), min/median/max
  steps: jumps of res over 250 us: count, median interval in s
  cyc:   rate of k_cycle_get_32 against true time, ppm (STAT lines, nominal 168 MHz)
  busy:  true duration of k_busy_wait(100 ms)
"""
import re
import sys
from pathlib import Path

from analyze import load, med, mmm


def slope(pts):
    n = len(pts)
    mx = sum(x for x, _ in pts) / n
    my = sum(y for _, y in pts) / n
    return sum((x - mx) * (y - my) for x, y in pts) / sum((x - mx) ** 2 for x, _ in pts)


def report(label, d, drawn):
    d = Path(d)
    for i, f in enumerate(sorted(d.glob("pins*.log"))):
        pins, _ = load(f)
        t = pins.get(0, [])
        if len(t) < 2:
            print(f"S {label} m{i} drawn={drawn[i]:+d} no edges")
            continue
        ks = range(1, len(t) + 1)
        meas = (slope([(x, 10000 * k) for k, x in zip(ks, t)]) - 1) * 1e6
        late = [x - 10000 * k for k, x in zip(ks, t)]
        res = [round(x - 10000 * k / (1 + drawn[i] * 1e-6)) for k, x in zip(ks, t)]
        jumps = [t[j] for j in range(1, len(res)) if abs(res[j] - res[j - 1]) > 250]
        gaps = [(b - a) / 1e6 for a, b in zip(jumps, jumps[1:])]
        console = d / f"console{i}.log"
        text = console.read_text(errors="replace") if console.exists() else ""
        cyc, base, previous, prev = [], 0, None, 0
        for up, c in re.findall(r"STAT up=(\d+) ticks=\d+ cyc=(\d+)", text):
            k = round(int(up) / 10)  # the STAT line follows edge k
            c = int(c)
            if previous is not None and c < previous:
                base += 1 << 32
            previous = c
            if 0 < k <= len(t):
                cyc.append((t[k - 1], base + c))
        cycppm = f"{(slope(cyc) / 168 - 1) * 1e6:+.1f}" if len(cyc) > 2 else "-"
        busy = pins.get(4, [])
        print(f"S {label} m{i}{'*' if i == len(drawn) - 1 else ''} drawn={drawn[i]:+d} meas={meas:+.1f} "
              f"own={len(t) * 10000}/{t[-1]} late={mmm(late)} res={mmm(res)} "
              f"steps={len(jumps)}@{f'{med(gaps):.2f}' if gaps else '-'} cyc={cycppm}"
              + (f" busy={busy[1] - busy[0]}" if len(busy) == 2 else ""))


if __name__ == "__main__":
    report(Path(sys.argv[1]).name, sys.argv[1], [int(x) for x in sys.argv[2].split(":")])
