#!/usr/bin/env python3
"""Summarise one probe run directory: one line per machine, all times in virtual us.

  analyze.py DIR...

up: last STAT uptime ms (printed once per second of the machine's own time)
p0: 10 ms k_sleep loop: edges, lateness against k*10000 (min/median/max)
p1: 500 us hardware alarm: edges, lateness against k*500 (min/median/max)
in: input ISR: pulses driven, interrupts seen, latency of the first edge after each pulse
rx: UART bytes received, latency after the sender's pin 6 edge (median/max)
busy/poll: virtual duration of k_busy_wait(100 ms) and of a 100 ms hardware-counter poll
sleep3: end of one k_sleep(3 s) minus 3000000
"""
import bisect
import hashlib
import re
import sys
from pathlib import Path


def med(v):
    s = sorted(v)
    return s[len(s) // 2] if s else None


def mmm(v):
    return f"{min(v)}/{med(v)}/{max(v)}" if v else "-"


def load(path):
    pins, drv = {}, []
    for line in path.read_text().splitlines():
        w = line.split()
        if len(w) >= 2 and w[1] == "DRV":
            drv.append(int(w[0]))
        elif len(w) == 4 and w[1] == "PIN":
            pins.setdefault(int(w[2]), []).append(int(w[0]))
    return pins, drv


def report(label, d):
    d = Path(d)
    files = sorted(d.glob("pins*.log"))
    data = [load(f) for f in files]
    sends = next((p[6] for p, _ in data if 6 in p), [])
    for i, (pins, drv) in enumerate(data):
        console = d / f"console{i}.log"
        text = console.read_text(errors="replace") if console.exists() else ""
        stats = re.findall(r"STAT up=(\d+) ticks=(\d+) cyc=(\d+) free=(\d+) alarms=(\d+) gpio=(\d+) rx=(\d+)", text)
        last = stats[-1] if stats else ("-",) * 7
        parts = [f"up={last[0]} cyc={last[2]} free={last[3]}"]
        for pin, period in ((0, 10000), (1, 500)):
            t = pins.get(pin, [])
            parts.append(f"p{pin}={len(t)} late={mmm([x - period * (k + 1) for k, x in enumerate(t)])}")
        seen = pins.get(2, [])
        lat = []
        for x in drv:
            j = bisect.bisect_left(seen, x)
            if j < len(seen):
                lat.append(seen[j] - x)
        parts.append(f"in={len(seen)}/{len(drv)} lat={mmm(lat)}")
        rx = pins.get(3, [])
        rxlat = []
        for x in rx:
            j = bisect.bisect_right(sends, x) - 1
            if j >= 0:
                rxlat.append(x - sends[j])
        parts.append(f"rx={len(rx)}/{2 * len(sends)} lat={mmm(rxlat)}")
        if 6 in pins:
            parts.append(f"send_late={mmm([x - (100000 * (k + 1) + 3000) for k, x in enumerate(pins[6])])}")
        for pin, name in ((4, "busy"), (5, "poll")):
            if len(pins.get(pin, [])) == 2:
                parts.append(f"{name}={pins[pin][1] - pins[pin][0]}@{pins[pin][0]}")
        if pins.get(7):
            parts.append(f"sleep3={pins[7][0] - 3000000}")
        digest = hashlib.sha256(files[i].read_bytes() + text.encode()).hexdigest()[:12]
        print(f"M {label} m{i} " + " ".join(parts) + f" sha={digest}")


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        report(Path(arg).name, arg)
