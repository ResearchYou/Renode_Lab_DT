#!/usr/bin/env python3
"""Analyse StreamGate probe outputs (logs and frame captures)."""
import json
import re
import sys
from pathlib import Path


def lines(p):
    return p.read_text(errors="replace").splitlines() if p.exists() else []


def first_diff(a, b):
    x, y = lines(a), lines(b)
    for i, (p, q) in enumerate(zip(x, y)):
        if p != q:
            return f"DIFFER line {i + 1}: {p[:140]!r} != {q[:140]!r}"
    if len(x) != len(y):
        return f"DIFFER lengths {len(x)} != {len(y)}"
    return f"identical ({len(x)} lines)"


def recs(p):
    out = []
    for l in lines(p):
        m = re.search(r" P REC c=(\d+) seq=(\d+) .* len=48", l)
        if m:
            t = int(l.split()[0])
            out.append((int(m[1]), int(m[2]), t))
    return out


def fast_gaps(p):
    by = {}
    for c, seq, t in recs(p):
        by.setdefault(c, []).append((t, seq))
    res = {}
    for c, v in by.items():
        v.sort()
        gaps = [v[i + 1][0] - v[i][0] for i in range(len(v) - 1)]
        res[c] = (max(gaps) if gaps else 0, len(v), v[0][0] if v else 0, v[-1][0] if v else 0)
    return res


def log_summary(d):
    d = Path(d)
    out = {}
    info = json.loads((d / "run.json").read_text()) if (d / "run.json").exists() else {}
    out["end_reached"] = info.get("end_reached")
    out["cpu_s"] = info.get("cpu_seconds")
    out["wall_s"] = info.get("wall_seconds")
    cpu = d / "cpu.txt"
    if cpu.exists():
        smp = [l.split() for l in cpu.read_text().splitlines()]
        if smp:
            out["meter_cpu_s"] = round(float(smp[-1][0]) - float(smp[0][0]), 2)
            out["peak_mib"] = int(max(int(s[1]) for s in smp) / 2**20)
    s = lines(d / "s.log")
    p = lines(d / "p.log")
    out["s_lines"] = len(s)
    out["p_lines"] = len(p)
    out["frames"] = sum(1 for l in lines(d / "frames.txt") if not l.startswith("#"))
    out["fast_gaps"] = fast_gaps(d / "p.log")
    eagain = [l for l in s if " TX_EAGAIN " in l]
    short = [l for l in s if " TX_SHORT " in l]
    block = [l for l in s if " BLOCK " in l]
    out["eagain"] = eagain[:6]
    out["short"] = short[:6]
    out["short_n"] = len(short)
    out["block"] = block[:6]
    close = [l for l in s if " CLOSE " in l]
    out["close"] = close[:10]
    accept = [l for l in s if " ACCEPT " in l]
    out["accept"] = accept[:10]
    out["accept_err"] = [l for l in s if "ACCEPT_ERR" in l][:10]
    eof = [l for l in p if " P EOF " in l]
    out["p_eof"] = eof[:10]
    out["p_end"] = [l for l in p if " P PEND " in l]
    out["last_s"] = s[-1] if s else ""
    out["stats"] = [l for l in s if " CST " in l][-4:]
    return out


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "summary"
    if mode == "diff":
        a, b = Path(sys.argv[2]), Path(sys.argv[3])
        for name in ("frames.txt", "s.log", "p.log"):
            print(f"{a.name} vs {b.name} {name}: {first_diff(a / name, b / name)}")
        return
    for d in sys.argv[2:] if mode == "summary" else sys.argv[1:]:
        d = Path(d)
        print(f"== {d.name}")
        print(json.dumps(log_summary(d), indent=1))


if __name__ == "__main__":
    main()
