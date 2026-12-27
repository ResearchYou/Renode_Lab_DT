#!/usr/bin/env python3
"""Plans of the bn02 probes for BusPeer.cs: gen_plan.py p1|p2|p3 SEED > plan.txt

p1: 30 tokens for each wait method and usage wait; p2: frames with a gap inside; p3: nobody else
on the bus until one master appears. The firmware is station 5, the highest master address 31.
"""
import random
import sys

TS, MAX_MASTER, BYTE_US = 5, 31, 260
WAITS, METHODS = (20, 25, 30, 35), (0, 1, 2)
GAPS, ABORTS = (30, 60, 100, 200), (0, 45, 95)
TOKEN, PFM, DER, CONFIG = 0, 1, 5, 128


def crc(data, start, poly):
    for b in data:
        start ^= b
        for _ in range(8):
            start = (start >> 1) ^ (poly if start & 1 else 0)
    return start


def frame(ftype, dst, src, data=b""):
    head = bytes([ftype, dst, src, 0, len(data)])
    out = b"\x55\xff" + head + bytes([crc(head, 0xFF, 0x81) ^ 0xFF])
    if data:
        c = crc(data, 0xFFFF, 0x8408) ^ 0xFFFF
        out += data + bytes([c & 0xFF, c >> 8])
    return out


def config(t, method, wait, abort, p1):
    return f"frame {t} {CONFIG} {TS} 6 {bytes([method, wait, abort, p1]).hex()}"


def plan(kind, seed):
    r = random.Random(f"{kind}:{seed}")
    out = [f"seed {seed}", f"ts {TS}", f"max_master {MAX_MASTER}", f"byte_us {BYTE_US}"]
    t = 100000
    if kind == "p1":
        out.append("noregen")
        for method in METHODS:
            for wait in WAITS:
                out.append(config(t, method, wait, 95, 1))
                t += 50000
                for _ in range(30):
                    out.append(f"frame {t + r.randrange(5000)} {TOKEN} {TS} 6")
                    t += 230000
    elif kind == "p2":
        out.append("noregen")
        number = 0
        for abort in ABORTS:
            out.append(config(t, 0, 25, abort, 0))
            t += 50000
            for gap in GAPS:
                for follow in ("rest", "new"):
                    for what in ("pfm", "der"):
                        for _ in range(3):
                            number += 1
                            if what == "pfm":
                                f, cut = frame(PFM, TS, 6), r.randrange(2, 8)
                            else:
                                f = frame(DER, TS, 6, bytes([1, 0, 0, 0, number >> 8, number & 255]))
                                cut = r.randrange(9, 16)
                            t += r.randrange(500)
                            rest_at = t + cut * BYTE_US + gap * 1000 - BYTE_US
                            tail = f[cut:] if follow == "rest" else frame(PFM, TS, 6)
                            out.append(f"# case {number} abort={abort} gap={gap} follow={follow} "
                                       f"what={what} cut={cut} at={t}")
                            out.append(f"raw {t} {f[:cut].hex()}")
                            out.append(f"raw {rest_at} {tail.hex()}")
                            check = rest_at + len(tail) * BYTE_US + 100000
                            out.append(f"raw {check} {frame(PFM, TS, 6).hex()}")
                            t = check + 100000
    elif kind == "p3":
        new = r.choice([a for a in range(MAX_MASTER + 1) if a != TS])
        join = 9000000 + r.randrange(2000000)
        out += [f"master {new} {r.randrange(2000, 6001, 100)} 0 {new} {new} 0", f"join {new} {join}"]
        t = 22000000
    else:
        raise SystemExit(f"unknown kind {kind}")
    out.append(f"end_us {t}")
    return "\n".join(["MSTPPLAN 1"] + [x for x in out if not x.startswith("#")]
                     + [x for x in out if x.startswith("#")]) + "\n"


if __name__ == "__main__":
    sys.stdout.write(plan(sys.argv[1], int(sys.argv[2])))
