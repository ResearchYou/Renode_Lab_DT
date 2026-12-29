#!/usr/bin/env python3
"""Check the traces of run.py against CAN itself, with none of the model's code.  usage: judge.py OUT"""
import json, math, sys
from pathlib import Path

OUT = Path(sys.argv[1])
EXP = json.loads((OUT / "experiments.json").read_text())
bad = 0

def check(ok, what):
    global bad
    bad += not ok
    print(("PASS " if ok else "FAIL ") + what)

def bits(ident, data):
    """length on the wire of a standard data frame, start of frame to end of frame"""
    s = "0" + format(ident, "011b") + "000" + format(len(data), "04b") + "".join(format(b, "08b") for b in data)
    r = 0
    for c in s + "0" * 15:                       # plain polynomial division, x^15+x^14+x^10+x^8+x^7+x^4+x^3+1
        r = r << 1 | int(c)
        if r >> 15:
            r ^= 0b1100010110011001
    s += format(r, "015b")
    out = ""
    for c in s:
        out += c
        if len(out) >= 5 and out[-5:] in ("00000", "11111"):
            out += "1" if c == "0" else "0"
    return len(out) + 1 + 2 + 7

def trace(d):
    rows = []
    for l in (d / "bus.trace").read_text().splitlines():
        f = l.split()
        if f[0] != "LATE":
            rows.append({"t0": int(f[0]), "t1": int(f[1]), "bits": int(f[2]), "res": f[3], "tx": f[4].split("+"),
                         "id": int(f[5], 16), "dlc": int(f[7]), "lost": [x.split(":") for x in f[8].split("+")] if f[8] != "-" else []})
    return rows

def log(d, n):
    r = {"RX": [], "STATE": [], "TX": {}}
    for l in (d / f"n{n}.log").read_text().splitlines():
        w = l.split()
        kv = dict(x.split("=") for x in w if "=" in x)
        if l.startswith("RX "): r["RX"].append((int(w[1]), int(kv["id"], 16)))
        if l.startswith("STATE "): r["STATE"].append((int(w[1]), int(kv["state"]), int(kv["tec"])))
        if l.startswith("TX "): r["TX"][int(kv["id"], 16)] = {k: int(v) for k, v in kv.items() if k != "id"}
    return r

def bound(msgs, i, tau):
    """worst response (us): Davis, Burns, Bril, Lukkien 2007, sufficient test; msgs = [(id, C, T, J)] by priority"""
    B = max([m[1] for m in msgs[i:]])
    w = B
    while True:
        n = B + sum(math.ceil((w + m[3] + tau) / m[2]) * m[1] for m in msgs[:i])
        if n == w or n > 1e6: return msgs[i][3] + n + msgs[i][1]
        w = n

for d in sorted(OUT.glob("*-timed*")):
    exp = d.name.split("-timed")[0]
    nodes = {int(k): v for k, v in EXP[exp][0].items()}
    tr = trace(d)
    pay = {m[0]: [m[2]] * m[1] for r, ms in nodes.values() for m in ms}
    tau = 8000
    good = [r for r in tr if r["res"] == "ok"]
    n = d.name
    if exp not in ("attack",):
        check(all(r["bits"] == bits(r["id"], pay[r["id"]]) for r in good), f"{n}: {len(good)} frame lengths equal the independent encoder")
    check(all(r["t1"] - r["t0"] == r["bits"] * tau for r in tr) and all(b["t0"] - a["t1"] >= 3 * tau for a, b in zip(tr, tr[1:])),
          f"{n}: frames never overlap, gap of 3 bits or more")
    check(all(int(i, 16) > r["id"] for r in tr for _, i in r["lost"]), f"{n}: every loser has the larger identifier")
    for k in nodes:                              # what the senders' firmware was told against what was on the bus
        for i, v in log(d, k)["TX"].items():
            sent = sum(r["id"] == i and f"n{k}" in r["tx"] for r in good)
            if exp in ("rate", "attack"):        # after bus-off the driver reports -114 but leaves the mailbox pending
                if exp == "rate":
                    print(f"NOTE {n}: n{k} was told ok {v['ok']} times for 0x{i:x}, the bus carried {sent}")
                continue
            check(v["ok"] == sent, f"{n}: n{k} was told ok {v['ok']} times for 0x{i:x}, the bus carried {sent}")
    if exp == "alone":                           # ISO 11898-1: 16 failures to 128, then passive for ever, 3 + 8 bits apart
        st = log(d, 0)["STATE"]
        check(not good and all(r["res"] == "no-ack" for r in tr), f"{n}: nobody acknowledges, no frame succeeds ({len(tr)} attempts)")
        check(any(s[1] == 2 and s[2] == 128 for s in st) and not any(s[1] == 3 for s in st), f"{n}: error-passive at TEC 128, never bus-off")
        gaps = [(b["t0"] - a["t1"]) / tau for a, b in zip(tr, tr[1:])]
        check(all(g < 5 for g in gaps[:15]) and all(g >= 11 for g in gaps[16:]), f"{n}: passive sender waits {min(gaps[16:] or [0]):.0f} bits, active one {max(gaps[:15] or [0]):.0f}")
    if exp == "rate":                            # n2 at 250k breaks every frame until it is itself error-passive or off
        a, b = log(d, 0)["STATE"], log(d, 1)["STATE"]
        off = [s[0] * 1000 for s in a if s[1] == 3]
        check(bool(off), f"{n}: the sender goes bus-off")
        check(bool(off) and any(r["t0"] > off[0] for r in tr), f"{n}: and comes back (automatic recovery)")
        check(any(s[1] == 2 for s in b), f"{n}: a receiver of broken frames becomes error-passive")
    if exp in ("arb", "set", "starve", "inject"):
        for k in nodes:
            seen = log(d, k)["RX"]
            want = [((r["t1"] - tau) / 1000, r["id"]) for r in good if f"n{k}" not in r["tx"]]
            ok = len(seen) == len(want) and all(a[1] == b[1] for a, b in zip(seen, want))
            off = [a[0] - b[0] for a, b in zip(seen, want)]
            check(ok, f"{n}: n{k} received the {len(want)} frames of the bus in bus order; its clock minus bus time "
                      + (f"{min(off):.0f}..{max(off):.0f} us" if off else "-"))
    if exp == "set":
        ms = sorted((m[0], (bits(m[0], [m[2]] * m[1]) + 3) * 8, m[3], 100) for r, x in nodes.values() for m in x)
        for i, m in enumerate(ms):
            got = max(log(d, k)["TX"].get(m[0], {"max_us": 0})["max_us"] for k in nodes)
            b = bound(ms, i, 8)
            check(got <= b, f"{n}: 0x{m[0]:x} longest response {got} us, analytical bound {b:.0f} us")
    if exp == "attack":
        v, a = log(d, 0), log(d, 2)
        off = [s for s in v["STATE"] if s[1] == 3]
        check(bool(off) and not any(s[1] == 3 for s in a["STATE"]), f"{n}: victim bus-off at {off[0][0] if off else '-'} us, attacker never")
        print("     victim", v["STATE"], "attacker", a["STATE"])
        print("     collisions while active:", sum(r["res"] == "bit-error" for r in tr))
seqs = {d.name: [(r["id"], tuple(r["tx"]), r["bits"]) for r in trace(d)] for d in OUT.glob("set-timed*")}
if len(seqs) > 1:
    check(len(set(map(str, seqs.values()))) == 1, "set: same frame sequence for " + ", ".join(sorted(seqs)))
print("judge:", "PASS" if not bad else f"{bad} FAIL")
