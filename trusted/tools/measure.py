#!/usr/bin/env python3
"""Read flown lk03 reader.log files and print the measured numbers.

    measure.py LOG                         calibration (default): TX spacing, first READ -> RX
    measure.py calib LOG
    measure.py m1 LOG                      firmware burst: bytes, order, duration, largest gap
    measure.py m2 READER_LOG [--console C] flood count reported by the firmware; lost
    measure.py m3 LOG                      READ line to first RX byte, each register length/CRC
    measure.py m4 ROOT...                  wall/processor/peak of run dirs with time.txt
    measure.py m5 RUN_DIR...               each step's time against its plan limit
    measure.py m6 LOG1 LOG2                first differing line of two logs
"""
import argparse
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

FLAG = 0x7E


def lines_of(path):
    import gzip

    path = Path(path)
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="ascii") as f:
            return f.read().splitlines()
    return path.read_text(encoding="ascii", errors="replace").splitlines()


def records(lines):
    """[(t, kind, rest)] for integer-stamped reader.log lines."""
    out = []
    for line in lines:
        w = line.split()
        if len(w) >= 2 and w[0].isdigit():
            out.append((int(w[0]), w[1], w[2:]))
    return out


def calib(lines):
    recs = records(lines)
    tx = [(t, int(w[0], 16)) for t, k, w in recs if k == "TX"]
    # TX bytes inside one frame: consecutive TX stamps at most 1000 us apart
    diffs = []
    for (t0, _), (t1, _) in zip(tx, tx[1:]):
        if t1 - t0 <= 1000:
            diffs.append(t1 - t0)
    spacing = Counter(diffs).most_common(1)[0][0] if diffs else None
    first_read = None
    first_rx = None
    for i, (t, k, w) in enumerate(recs):
        if k == "READ":
            first_read = (t, " ".join(w))
            for t2, k2, w2 in recs[i + 1:]:
                if k2 == "RX":
                    first_rx = (t2, w2[0] if w2 else "")
                    break
            break
    return {
        "tx_spacing": spacing,
        "tx_min": min(diffs) if diffs else None,
        "tx_max": max(diffs) if diffs else None,
        "tx_n": len(diffs),
        "first_read": first_read,
        "first_rx": first_rx,
        "diff": (first_rx[0] - first_read[0]) if first_read and first_rx else None,
    }


def m1(lines, gap_threshold=500000):
    rx = [(t, int(w[0], 16)) for t, k, w in records(lines) if k == "RX"]
    runs = []
    cur = []
    for item in rx:
        if cur and item[0] - cur[-1][0] > gap_threshold:
            runs.append(cur)
            cur = []
        cur.append(item)
    if cur:
        runs.append(cur)
    out = []
    for run in runs:
        data = [b for _, b in run]
        want = [(i & 0xFF) for i in range(len(data))]
        gaps = [run[i + 1][0] - run[i][0] for i in range(len(run) - 1)]
        mg = max(range(len(gaps)), key=lambda i: gaps[i]) if gaps else None
        out.append({
            "bytes": len(run),
            "first": run[0][0],
            "last": run[-1][0],
            "duration_us": run[-1][0] - run[0][0],
            "in_order": data == want,
            "max_gap_us": gaps[mg] if mg is not None else 0,
            "max_gap_at": mg,
            "max_gap_bytes": (data[mg], data[mg + 1]) if mg is not None else None,
        })
    return out


def _frames_from_bytes(stream):
    """[(prefix_hex, raw_bytes)] flag-delimited groups in a byte stream."""
    out = []
    cur = []
    seen = False
    for b in stream:
        if b == FLAG:
            if seen:
                out.append(bytes(cur))
            seen = True
            cur = []
        else:
            cur.append(b)
    return out


def m2(reader_log, console=None):
    lines = lines_of(reader_log)
    recs = records(lines)
    tx = [int(w[0], 16) for t, k, w in recs if k == "TX"]
    rx = [int(w[0], 16) for t, k, w in recs if k == "RX"]
    tx_frames = [f for f in _frames_from_bytes(tx) if len(f) >= 4]
    rx_frames = [f for f in _frames_from_bytes(rx) if len(f) >= 4]
    last = None
    if rx_frames:
        f = rx_frames[-1]
        info = f[2:-2]
        last = {"info_hex": info.hex(), "count": int.from_bytes(info[:4], "big")
                if len(info) >= 4 else None}
    count = lost = None
    console_text = ""
    if console:
        console_text = Path(console).read_text(encoding="ascii", errors="replace")
    elif Path(reader_log).with_name("console.log").exists():
        console_text = Path(reader_log).with_name("console.log").read_text(
            encoding="ascii", errors="replace")
    m = re.search(r"M2 COUNT (\d+) LOST (\d+)", console_text)
    if m:
        count, lost = int(m.group(1)), int(m.group(2))
    if count is None and last and last["count"] is not None:
        count = last["count"]
        lost = 1000 - count
    return {"tx_frames": len(tx_frames), "rx_bytes": len(rx), "last_frame": last,
            "count": count, "lost": lost,
            "console_line": m.group(0) if m else None}


def m3(lines):
    recs = records(lines)
    out = []
    for i, (t, k, w) in enumerate(recs):
        if k != "READ":
            continue
        first = None
        for t2, k2, w2 in recs[i + 1:]:
            if k2 == "RX":
                first = t2
                break
        out.append({"reg": w[0], "serial": w[1], "n": int(w[2]), "read_t": t,
                    "rx_t": first, "diff_us": first - t if first is not None else None})
    return out


def _read_time(path):
    text = Path(path).read_text(encoding="ascii")
    d = {}
    for k, v in re.findall(r"(\w+)=([0-9.]+)", text):
        d[k] = float(v)
    return d


def m4(roots):
    runs = []
    for root in map(Path, roots):
        if (root / "time.txt").exists():
            dirs = [root]
        else:
            dirs = sorted(p.parent for p in root.glob("*/time.txt"))
            dirs += sorted(p.parent for p in root.glob("*/*/time.txt"))
        seen = set()
        for d in dirs:
            if d in seen:
                continue
            seen.add(d)
            t = _read_time(d / "time.txt")
            wall = t.get("wall")
            proc = (t.get("user", 0) + t.get("sys", 0))
            runs.append({"label": d.name, "wall": wall, "proc": proc,
                         "maxrss_kb": t.get("maxrss_kb")})
    groups = {}
    for r in runs:
        lab = r["label"]
        if "spin" in lab:
            g = "spin"
        elif lab.startswith("l1"):
            g = "plain-L1"
        elif lab.startswith("l2"):
            g = "plain-L2"
        else:
            g = "other"
        groups.setdefault(g, []).append(r)

    def summ(vals):
        vals = [v for v in vals if v is not None]
        if not vals:
            return None
        return {"min": min(vals), "median": statistics.median(vals), "max": max(vals)}

    summary = {}
    for g, rs in groups.items():
        summary[g] = {
            "n": len(rs),
            "wall_s": summ([r["wall"] for r in rs]),
            "proc_s": summ([r["proc"] for r in rs]),
            "maxrss_kb": summ([r["maxrss_kb"] for r in rs]),
        }
    return {"runs": runs, "summary": summary}


def read_plan(path):
    lines = Path(path).read_text(encoding="ascii").splitlines()
    steps = []
    end = None
    for row in lines:
        w = row.split()
        if not w:
            continue
        if w[0] == "end":
            end = int(w[1])
        elif w[0] == "step":
            d = {"i": int(w[1]), "kind": w[2]}
            for kv in w[3:]:
                k, v = kv.split("=")
                if k != "what":
                    d[k] = int(v)
            steps.append(d)
    return steps, end


def m5(run_dir):
    lines = lines_of(Path(run_dir) / "reader.log")
    recs = records(lines)
    steps, end = read_plan(Path(run_dir) / "plan.txt")
    starts = {}
    end_t = None
    for t, k, w in recs:
        if k == "EV" and len(w) >= 2 and w[0] == "step":
            starts[int(w[1])] = t
        elif k == "END":
            end_t = t
    rows = []
    for i, s in enumerate(steps):
        t0 = starts.get(i)
        if t0 is None or "limit" not in s:
            continue
        if i + 1 < len(steps):
            t1 = starts.get(i + 1)
            if t1 is None:
                continue
            dur = t1 - t0 - steps[i + 1].get("gap", 0)
            last = False
        else:
            # the reader logs no "done" for the last step; record it but exclude from shares
            dur = (end_t - t0) if end_t is not None else None
            last = True
        rows.append({"i": i, "kind": s["kind"], "start": t0, "limit": s["limit"],
                     "took": dur,
                     "share": (dur / s["limit"]) if (not last and s["limit"]) else None,
                     "last": last})
    return rows


def m6(path1, path2):
    a = Path(path1).read_text(encoding="ascii", errors="replace").splitlines()
    b = Path(path2).read_text(encoding="ascii", errors="replace").splitlines()
    n = min(len(a), len(b))
    for i in range(n):
        if a[i] != b[i]:
            return {"line": i + 1, "a": a[i], "b": b[i], "same": False}
    if len(a) != len(b):
        return {"line": n + 1, "a": a[n] if n < len(a) else "<end>",
                "b": b[n] if n < len(b) else "<end>", "same": False}
    return {"line": None, "a": None, "b": None, "same": True}


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    cmds = ("calib", "m1", "m2", "m3", "m4", "m5", "m6")
    if argv and argv[0] not in cmds and argv[0] not in ("-h", "--help"):
        argv = ["calib"] + list(argv)
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    for name in ("calib", "m1", "m3"):
        p = sub.add_parser(name)
        p.add_argument("log")
    p = sub.add_parser("m2")
    p.add_argument("log")
    p.add_argument("--console")
    p = sub.add_parser("m4")
    p.add_argument("roots", nargs="+")
    p = sub.add_parser("m5")
    p.add_argument("dirs", nargs="+")
    p = sub.add_parser("m6")
    p.add_argument("log1")
    p.add_argument("log2")
    a = ap.parse_args(argv)

    if a.cmd == "calib":
        log = a.log
        c = calib(lines_of(log))
        print(f"reader bytes inside a frame: spacing={c['tx_spacing']} us "
              f"min={c['tx_min']} max={c['tx_max']} n={c['tx_n']}")
        if c["first_read"]:
            print(f"first READ: {c['first_read'][0]} {c['first_read'][1]}")
        if c["first_rx"]:
            print(f"first RX after it: {c['first_rx'][0]} {c['first_rx'][1]}")
        print(f"difference: {c['diff']} us")
        return 0
    if a.cmd == "m1":
        for r in m1(lines_of(a.log)):
            print(f"burst bytes={r['bytes']} first={r['first']} last={r['last']} "
                  f"duration_us={r['duration_us']} in_order={r['in_order']} "
                  f"max_gap_us={r['max_gap_us']} after_byte_index={r['max_gap_at']}")
        return 0
    if a.cmd == "m2":
        r = m2(a.log, a.console)
        print(f"flood frames sent={(r['tx_frames'])} count={r['count']} lost={r['lost']} "
              f"last_frame_count={r['last_frame']['count'] if r['last_frame'] else None} "
              f"console={r['console_line']}")
        return 0
    if a.cmd == "m3":
        for r in m3(lines_of(a.log)):
            d = r["diff_us"]
            extra = ""
            if r["n"] == 900 and d is not None:
                extra = f" margin_left={(100000 - d) / 100000 * 100:.2f}%"
            print(f"READ reg={r['reg']} serial={r['serial']} n={r['n']} "
                  f"t_read={r['read_t']} t_rx={r['rx_t']} diff_us={d}{extra}")
        return 0
    if a.cmd == "m4":
        r = m4(a.roots)
        for x in r["runs"]:
            print(f"{x['label']}: wall={x['wall']} proc={x['proc']:.2f} "
                  f"maxrss_kb={x['maxrss_kb']}")
        for g, s in r["summary"].items():
            print(f"{g} n={s['n']} wall_s={s['wall_s']} proc_s={s['proc_s']} "
                  f"maxrss_kb={s['maxrss_kb']}")
        return 0
    if a.cmd == "m5":
        for d in a.dirs:
            rows = m5(d)
            real = [r for r in rows if not r["last"] and r["share"] is not None]
            top = max(real, key=lambda r: r["share"]) if real else None
            inter = [r for r in real if r["kind"] not in ("noise", "dup")]
            top_inter = max(inter, key=lambda r: r["share"]) if inter else None
            at = [r for r in real if abs(r["share"] - 1.0) < 1e-9]
            controlled = [r for r in inter if abs(r["share"] - 1.0) >= 1e-9]
            top_controlled = max(controlled, key=lambda r: r["share"]) if controlled else None
            def fmt(r):
                return "-" if r is None else f"{r['kind']}#{r['i']} share={r['share']:.4f}"
            print(f"{Path(d).name}: nearest={fmt(top)} "
                  f"interactive_nearest={fmt(top_inter)} "
                  f"completed_nearest={fmt(top_controlled)} at_limit={len(at)} "
                  f"({','.join(f'{r[chr(107)+chr(105)+chr(110)+chr(100)]}#{r[chr(105)]}' for r in at)})")
        return 0
    if a.cmd == "m6":
        r = m6(a.log1, a.log2)
        if r["same"]:
            print("same bytes")
        else:
            print(f"first difference line {r['line']}: A={r['a']!r} B={r['b']!r}")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())