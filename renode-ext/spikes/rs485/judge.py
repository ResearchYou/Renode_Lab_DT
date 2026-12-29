#!/usr/bin/env python3
"""Check the bus traces with nothing of the model: character times, direction, Modbus frames.  usage: judge.py OUT"""
import sys
from pathlib import Path

bad = 0
def check(ok, what):
    global bad
    bad += not ok
    print(("PASS " if ok else "FAIL ") + what)

def crc(b):
    r = 0xFFFF
    for x in b:
        r ^= x
        for _ in range(8):
            r = r >> 1 ^ (0xA001 if r & 1 else 0)
    return r

for d in sorted(Path(sys.argv[1]).glob("*-timed*")):
    modbus = d.name.startswith("modbus")
    n = 9 if modbus else 8                      # data bits on the wire; Modbus here is 8E1
    bit = 1e9 / 9600
    tx, rx, de = [], [], []
    for l in (d / "bus.trace").read_text().splitlines():
        w = l.split()
        if w[0] == "TX": tx.append((w[1], int(w[2]), int(w[3]), int(w[4], 16) >> 1 & (1 << n) - 1))
        if w[0] == "RX": rx.append((w[1], int(w[2]), int(w[3], 16), w[4:]))
        if w[0] == "DE": de.append((w[1], int(w[3]), w[2] == "1"))
    if d.name.startswith("modbus-baud"):
        check(any("FE" in r[3] for r in rx) or not rx, f"{d.name}: receiver at another rate sees framing errors ({sum('FE' in r[3] for r in rx)} of {len(rx)})")
        continue
    check(all(abs((b - a) - (n + 2) * bit) < 200 for _, a, b, _ in tx), f"{d.name}: {len(tx)} characters last {n + 2} bits of 9600 baud")
    def driven(who, a, b):
        on = False; since = 0
        for w, t, v in de:
            if w != who: continue
            if v: on, since = True, t
            elif on:
                if since <= a and t >= b: return True
                on = False
        return on and since <= a
    whole = [t for t in tx if driven(*t[:3])]
    kind = d.name.split("-")[0]
    if kind in ("right", "modbus"):
        check(len(whole) == len(tx), f"{d.name}: DE covers every character")
        check([(r[2]) for r in rx] == [t[3] for t in tx] and all(abs(r[1] - t[1] - (n + 1.5) * bit) < 2 * n + 400 and r[0] != t[0] for r, t in zip(rx, tx)),
              f"{d.name}: every character arrives once, at the other station, sampled {n + 1.5} bits after its start")
        frames, cur = [], []
        for t in tx:
            if cur and (t[1] - cur[-1][2] > 1.5 * (n + 2) * bit or t[0] != cur[-1][0]):
                frames.append(cur); cur = []
            cur.append(t)
        frames.append(cur)
        check(all(crc([c[3] & 255 for c in f]) == 0 for f in frames), f"{d.name}: {len(frames)} frames, every check value right")
        gap = min(b[0][1] - a[-1][2] for a, b in zip(frames, frames[1:])) / 1000
        check(not modbus or gap >= 3.5 * 11 * bit / 1000, f"{d.name}: shortest silence between frames {gap:.0f} us (3.5 characters are {3.5 * (n + 2) * bit / 1000:.0f} us)")
    elif kind == "long":
        # Both drivers enabled: neither station listens then, so the damage shows in what is missing.
        on, over, both = {}, [], None
        for w, t, v in de:
            on[w] = v
            if sum(on.values()) > 1 and both is None: both = t
            if sum(on.values()) < 2 and both is not None: over.append((both, t)); both = None
        lost = [t for t in tx if any(a <= t[1] and t[2] <= b for a, b in over)]
        heard = [t for t in lost if any(t[1] < r[1] < t[2] for r in rx)]
        check(len(over) == 20 and lost and not heard, f"{d.name}: two drivers enabled {len(over)} times, first for "
              f"{(over[0][1] - over[0][0]) / 1000 if over else 0:.0f} us; {len(lost)} characters sent then, {len(heard)} heard")
    else:
        cut = [t for t in tx if t not in whole]
        hit = sum("HIT" in r[3] for r in rx)
        check(bool(cut) or hit > 0, f"{d.name}: {len(cut)} characters not covered by DE, {hit} received while two drivers fought")
        if cut:
            t = cut[0]
            off = [x for w, x, v in de if w == t[0] and not v and x >= t[1]][0]
            got = [r for r in rx if t[1] < r[1] < t[2] + bit]
            print(f"     first: {t[0]} sent {t[3]:02X}, DE fell {(off - t[1]) / bit:.1f} bits into it, the others read {[f'{r[2]:02X}' for r in got] or 'nothing'}")
print("judge:", "PASS" if not bad else f"{bad} FAIL")
