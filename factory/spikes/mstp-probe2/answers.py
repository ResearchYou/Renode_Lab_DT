#!/usr/bin/env python3
"""Answers of the bn02 probes from a pod's output: answers.py p1|p2|p3 ROW.bus.log ROW.plan"""
import sys


def crc(data, start, poly):
    for b in data:
        start ^= b
        for _ in range(8):
            start = (start >> 1) ^ (poly if start & 1 else 0)
    return start


def frames(path):
    """(first byte, last byte, who, type, dst, src, data) of every frame with good check values."""
    parts, out = {}, []
    for line in open(path, encoding="ascii"):
        w = line.split()
        if w[1] == "TX":
            who, byte = int(w[2]), int(w[3], 16)
        elif w[1] == "RX":
            who, byte = "fw", int(w[2], 16)
        else:
            continue
        buf = parts.setdefault(who, [])
        if (not buf and byte != 0x55) or (len(buf) == 1 and byte != 0xFF):
            del buf[:]
            continue
        buf.append((int(w[0]), byte))
        v = [b for _, b in buf]
        if len(v) < 8:
            continue
        length = v[5] * 256 + v[6]
        if crc(v[2:8], 0xFF, 0x81) != 0x55:
            del buf[:]
        elif len(v) >= (10 + length if length else 8):
            out.append((buf[0][0], buf[-1][0], who, v[2], v[3], v[4], bytes(v[8:8 + length])))
            del buf[:]
    return out


def spread(v):
    v = sorted(v)
    return f"n={len(v)} least={v[0]} med={v[len(v) // 2]} most={v[-1]}" if v else "n=0"


def p1(path, plan):
    got, key, step = {}, None, []
    for f in frames(path):
        if f[2] != "fw":
            if f[3] == 128:
                key = (f[6][0], f[6][1])
            step = [] if f[3] in (0, 128) else step
            continue
        step.append(f)
        if len(step) == 2 and step[1][3] == 0:
            got.setdefault((*key, "retry"), []).append(step[1][0] - step[0][1])
        elif len(step) == 3 and step[2][3] == 1:
            got.setdefault((*key, "search"), []).append(step[2][0] - step[1][1])
    names = ("absolute-tick", "k_timer", "relative")
    for (method, wait, what), v in sorted(got.items()):
        print(f"{names[method]:13s} {wait} ms {what:6s} us {spread(v)}")


def p2(path, plan):
    fw = [f for f in frames(path) if f[2] == "fw"]
    cells = {}
    for line in open(plan, encoding="ascii"):
        if not line.startswith("# case"):
            continue
        d = dict(x.split("=") for x in line.split()[3:])
        at, gap, k = int(d["at"]), int(d["gap"]) * 1000, int(d["cut"])
        rest = at + k * 260 + gap - 260
        length = 8 if d["follow"] == "new" else (8 if d["what"] == "pfm" else 16) - k
        check = rest + length * 260 + 100000
        first = [f for f in fw if rest <= f[0] < check]
        second = [f for f in fw if check <= f[0] < check + 100000]
        key = (int(d["abort"]), gap // 1000, d["follow"], d["what"])
        cells.setdefault(key, []).append((bool(first), bool(second)))
    print("abort_ms gap_ms follow what: answered the frame after the gap, answered the check poll")
    for key, v in sorted(cells.items()):
        print(*key, f"{sum(a for a, _ in v)}/{len(v)}", f"{sum(b for _, b in v)}/{len(v)}")


def p3(path, plan):
    join = next(int(w.split()[2]) for w in open(plan) if w.startswith("join"))
    new = next(int(w.split()[1]) for w in open(plan) if w.startswith("join"))
    every = frames(path)
    fw = [f for f in every if f[2] == "fw"]
    polls = [f for f in fw if f[3] == 1]
    print(f"new={new} join={join}")
    print(f"first firmware frame at {fw[0][0]}: type={fw[0][3]} dst={fw[0][4]}")
    first_round = []
    for f in fw:
        if f[3] != 1:
            break
        first_round.append(f)
    print(f"first round: {len(first_round)} polls of {len({p[4] for p in first_round})} addresses, "
          f"last one at {first_round[-1][0]}, gaps "
          f"{spread([b[0] - a[1] for a, b in zip(first_round, first_round[1:])])}")
    before = [p for p in polls[len(first_round):] if p[0] < join]
    print(f"maintenance polls before the join: {len(before)}, between them us "
          f"{spread([b[0] - a[0] for a, b in zip(before, before[1:])])}")
    print(f"other frames before the join: {spread([f[0] for f in fw if f[3] != 1 and f[0] < join])}")
    poll = next((p for p in polls if p[0] >= join and p[4] == new), None)
    token = next((f for f in fw if f[0] >= join and f[3] == 0 and f[4] == new), None)
    if poll and token:
        print(f"polled {poll[0] - join} us after the join, token to it {token[0] - join} us after")
    else:
        print("the new master was not found")
    end = every[-1][1]
    back = [f for f in every if f[2] == new and f[0] >= join]
    print(f"frames: firmware {len(fw)}, new master {len(back)}, last at {end}; "
          f"tokens from the new master {sum(f[3] == 0 for f in back)}")


if __name__ == "__main__":
    {"p1": p1, "p2": p2, "p3": p3}[sys.argv[1]](sys.argv[2], sys.argv[3])
