#!/usr/bin/env python3
"""Draw the bus plan of one run for BusPeer.cs: gen_plan.py KIND SEED > plan.txt

KIND: ring (the whole run), q1 (byte delivery), poll, token, lost (the timed measurements).
The firmware's address is 5 and the highest master address 31. Same KIND and SEED: same bytes.
"""
import random
import sys

TS, MAX_MASTER, BYTE_US = 5, 31, 260


def master(addr, think, alive, ns, ps, tokens):
    return f"master {addr} {think} {int(alive)} {ns} {ps} {tokens}"


def plan(kind, seed):
    r = random.Random(f"{kind}:{seed}")
    out = [f"seed {seed}", f"ts {TS}", f"max_master {MAX_MASTER}", f"byte_us {BYTE_US}"]
    if kind == "ring":
        low, new = r.randint(1, 3), TS + 1
        h1 = r.randint(8, 9)
        h2 = h1 + r.randint(2, 3)
        think = [r.randrange(2000, 6001, 100) for _ in range(4)]
        # low's poll pointer is just below the firmware, and its first token is due a poll
        out += ["end_us 30000000",
                master(low, think[0], True, h1, TS - 1, 49),
                master(h1, think[1], True, h2, h1, 0),
                master(h2, think[2], True, low, h2, 0),
                master(new, think[3], False, new, new, 0),
                f"start {low} 100000",
                f"stop {h1} {6000000 + r.randrange(1000000)}",
                f"join {new} {9000000 + r.randrange(1000000)}",
                f"lose {low} {21000000 + r.randrange(1000000)}"]
        for at, what in ((3, "now"), (8, "later"), (17, "now"), (26, "later")):
            out.append(f"req {h2} {at * 1000000 + r.randrange(500000)} {what} {r.randrange(1, 2**31)}")
        for at, what in ((4, "badcrc"), (14, "other")):
            out.append(f"noise {h2} {at * 1000000 + r.randrange(500000)} {what}")
    elif kind == "q1":
        out += ["noregen", "end_us 900000"]
        for i in range(25):
            data = bytes((i * 8 + k) & 0x3F for k in range(8))
            out.append(f"raw {300000 + i * 5000} {data.hex()}")
        out.append(f"raw 600000 {bytes(range(100)).hex()}")
    elif kind == "poll":
        out += ["noregen", "end_us 1200000"]
        for i in range(50):
            out.append(f"frame {100000 + i * 20000 + r.randrange(500)} 1 {TS} 1")
    elif kind == "token":
        out += ["noregen", "end_us 3000000", master(6, 3000, True, TS, TS - 1, 0), "start 6 100000"]
    elif kind == "lost":
        # the station above takes each token, sends one frame and never passes it on
        out += ["end_us 29500000", master(6, 3000, True, TS, TS - 1, 0), "drop 6", "start 6 100000"]
    else:
        raise SystemExit(f"unknown kind {kind}")
    return "\n".join(["MSTPPLAN 1"] + out) + "\n"


if __name__ == "__main__":
    sys.stdout.write(plan(sys.argv[1], int(sys.argv[2])))
