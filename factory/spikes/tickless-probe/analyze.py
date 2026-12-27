#!/usr/bin/env python3
"""Numbers of the README from the peer's logs: analyze.py q2|q3|q4 LOG...

q2: request's last byte to the answer's first byte, and whether every answer is right.
q3: IRQ raise to the first status read, and the number of extra reads with status 0.
q4: periods between the bytes 0x53 (start) and 0x54 (after each sleep).
All times are the peer's virtual microseconds (the synced `sync=` value).
"""

import re
import statistics
import sys


def lines(path):
    with open(path) as f:
        for line in f:
            t, _, rest = line.strip().partition(" ")
            fields = dict(re.findall(r"(\w+)=(\S+)", rest))
            yield int(t), rest.split(" ")[0], fields


def stats(values):
    return "n=%d min=%.2f median=%.2f max=%.2f" % (
        len(values),
        min(values),
        statistics.median(values),
        max(values),
    )


def q2(path):
    last_tx, got, lat, bad = None, {}, [], 0
    req = None
    for t, kind, f in lines(path):
        if kind == "TX":
            req, last_tx = int(f["req"]), float(t)
            got[req] = []
        elif kind == "RX" and req is not None:
            if not got[req]:
                lat.append(float(f["sync"]) - last_tx)
            got[req].append(int(f["b"], 16))
    for seq, answer in got.items():
        if answer != [seq, 0x3C, 0xC3, seq ^ 0xAA]:
            bad += 1
    return "%s requests=%d wrong_or_missing=%d" % (stats(lat), len(got), bad)


def q3(path):
    raised, lat, extra = None, [], 0
    for t, kind, f in lines(path):
        if kind == "RAISE":
            raised = t
        elif kind == "READ" and f["status"] == "01":
            lat.append(float(f["sync"]) - raised)
        elif kind == "READ":
            extra += 1
    return "%s extra_reads_status0=%d" % (stats(lat), extra)


def q4(path):
    marks = []
    for _, kind, f in lines(path):
        if kind == "RX" and f["b"] in ("53", "54"):
            if f["b"] == "53":
                marks = []  # the boot banner also holds an 'S'
            marks.append(float(f["sync"]))
    periods = [b - a for a, b in zip(marks, marks[1:])]
    return "%s sum=%.2f" % (stats(periods), sum(periods))


if __name__ == "__main__":
    for p in sys.argv[2:]:
        print(p.rsplit("/", 1)[-1], {"q2": q2, "q3": q3, "q4": q4}[sys.argv[1]](p))
