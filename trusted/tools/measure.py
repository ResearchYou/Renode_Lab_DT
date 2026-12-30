#!/usr/bin/env python3
"""Read flown MedPanel probe outputs (panel.log and console.log, plus time.txt for cost) and
print the numbers of M1..M7.

    measure.py m1 RUN_DIR
    measure.py m2 RUN_DIR
    measure.py m3 RUN_DIR [RUN_DIR ...]
    measure.py m4 RUN_DIR
    measure.py m5 RUN_DIR
    measure.py cost RUN_DIR [RUN_DIR ...]
    measure.py m7 DIR_A DIR_B [REF_L1 REF_L2]
"""
import argparse
import hashlib
import re
import statistics
from pathlib import Path

LOG_GRAMMAR = re.compile(r"^[0-9]+ (S|EV|IN|D|BZ|LAMP|STAMP|END)( |$)")
D_RE = re.compile(r"^(\d+) D (\d+) (\d+) (\d+) (.*)$")
IN_RE = re.compile(r"^(\d+) IN (\d+) ([01])$")
BZ_RE = re.compile(r"^(\d+) BZ ([01])$")
LAMP_RE = re.compile(r"^(\d+) LAMP ([01])$")
TIME_RE = re.compile(r"wall=([0-9.]+) user=([0-9.]+) sys=([0-9.]+) maxrss_kb=(\d+)")


def read_lines(path):
    p = Path(path)
    if not p.exists():
        return []
    return p.read_text(encoding="ascii", errors="replace").splitlines()


def bad_log_lines(lines):
    return [x for x in lines if not LOG_GRAMMAR.match(x)]


def stats(values):
    values = list(values)
    if not values:
        return None
    med = statistics.median(values)
    if isinstance(med, float) and med.is_integer():
        med = int(med)
    return min(values), med, max(values)


def fmt_stats(values):
    s = stats(values)
    if s is None:
        return "n=0"
    return f"least={s[0]} median={s[1]} most={s[2]}"


def parse_console_records(lines, prefix):
    """Lines starting with `prefix ` -> list of whitespace fields after the prefix."""
    out = []
    for line in lines:
        if line.startswith(prefix + " "):
            out.append(line[len(prefix) + 1:].split())
    return out


def m1(directory):
    d = Path(directory)
    panel = read_lines(d / "panel.log")
    console = read_lines(d / "console.log")
    edges = []
    for line in panel:
        m = IN_RE.match(line)
        if m:
            edges.append((int(m.group(1)), m.group(2), m.group(3)))
    result = {}
    for tag, name in (("M1I", "irq"), ("M1P", "poll")):
        recs = parse_console_records(console, tag)
        if not recs:
            continue
        times = [int(r[1]) for r in recs]
        n = min(len(edges), len(times))
        diffs = [times[i] - edges[i][0] for i in range(n)]
        result[name] = {"n": n, "edges": len(edges), "times": len(times),
                        "least": stats(diffs)[0], "median": stats(diffs)[1],
                        "most": stats(diffs)[2]}
        print(f"m1 {name}: driven_edges={len(edges)} handler_times={len(times)} "
              f"matched={n} latency_us {fmt_stats(diffs)}")
    return result


def m2_expected():
    exp = [(0, 0, 24, "0123456789abcdefghijklmn"),
           (1, 0, 24, "ABCDEFGHIJKLMNOPQRSTUVWX")]
    for w in range(2, 52):
        exp.append((w & 1, w % 20, 2, chr(ord("A") + w % 26) + chr(ord("0") + w % 10)))
    return exp


def m2(directory):
    d = Path(directory)
    panel = read_lines(d / "panel.log")
    console = read_lines(d / "console.log")
    dlines = []
    for line in panel:
        m = D_RE.match(line)
        if m:
            dlines.append((int(m.group(1)), int(m.group(2)), int(m.group(3)),
                           int(m.group(4)), m.group(5)))
    times = []
    for r in parse_console_records(console, "M2W"):
        times.append((int(r[1]), int(r[2])))
    expected = m2_expected()
    ordered = len(dlines) == 52 and len(times) == 52
    text_ok = ordered and all(
        (dlines[i][1], dlines[i][2], dlines[i][3], dlines[i][4]) == expected[i]
        for i in range(52))
    print(f"m2 frames_D={len(dlines)} firmware_writes={len(times)} "
          f"count_ok={len(dlines) == 52 and len(times) == 52} ordered_text_ok={text_ok}")
    if ordered:
        before = [dlines[i][0] - times[i][0] for i in range(52)]
        after = [dlines[i][0] - times[i][1] for i in range(52)]
        dur = [times[i][1] - times[i][0] for i in range(52)]
        inside = sum(1 for i in range(52) if times[i][0] <= dlines[i][0] <= times[i][1])
        print(f"m2 D_stamp - t_before_us {fmt_stats(before)}")
        print(f"m2 D_stamp - t_after_us {fmt_stats(after)}")
        print(f"m2 per_write_t_after - t_before_us {fmt_stats(dur)}")
        print(f"m2 D_stamp in [t_before,t_after]: {inside}/52")
        return {"frames": len(dlines), "writes": len(times), "ordered": text_ok,
                "before": stats(before), "after": stats(after), "duration": stats(dur)}
    return {"frames": len(dlines), "writes": len(times), "ordered": False}


def parse_time_txt(path):
    p = Path(path)
    if not p.exists():
        return None
    m = TIME_RE.search(p.read_text(encoding="ascii", errors="replace"))
    if not m:
        return None
    wall, user, sys, rss = float(m.group(1)), float(m.group(2)), float(m.group(3)), int(m.group(4))
    return {"wall": wall, "user": user, "sys": sys, "proc": user + sys, "maxrss_kb": rss}


def m3(directories):
    out = {}
    for directory in directories:
        d = Path(directory)
        console = read_lines(d / "console.log")
        calls = parse_console_records(console, "M3CALLS")
        reads = parse_console_records(console, "M3READ")
        tt = parse_time_txt(d / "time.txt")
        info = {"time": tt}
        if calls:
            fields = dict(x.split("=", 1) for x in calls[0] if "=" in x)
            total = int(fields.get("total", "0"))
            info["calls"] = {"n": 1000, "total_us": total, "per_call_us": total / 1000.0}
            print(f"m3 calls {d.name}: 1000 mp_pump_read calls = {total} us, "
                  f"{total / 1000.0:.3f} us per call")
        if reads:
            fields = dict(x.split("=", 1) for x in reads[0] if "=" in x)
            info["read"] = fields
            line = (f"m3 read {d.name}: n={fields.get('n')} interval={fields.get('interval')} us")
            if tt:
                line += (f" wall={tt['wall']} proc={tt['proc']} "
                         f"(user={tt['user']} sys={tt['sys']}) maxrss_kb={tt['maxrss_kb']}")
            print(line)
        out[d.name] = info
    return out


def m4(directory):
    d = Path(directory)
    panel = read_lines(d / "panel.log")
    console = read_lines(d / "console.log")
    bz = [(int(m.group(1)), int(m.group(2))) for m in (BZ_RE.match(x) for x in panel) if m]
    lamp = [(int(m.group(1)), int(m.group(2))) for m in (LAMP_RE.match(x) for x in panel) if m]
    toggles = []
    for r in parse_console_records(console, "M4T"):
        toggles.append((int(r[1]), int(r[2]), int(r[3]), int(r[4])))
    n = min(len(bz), len(lamp), len(toggles))
    print(f"m4 firmware_toggles={len(toggles)} BZ_lines={len(bz)} LAMP_lines={len(lamp)}")
    bz_before = [bz[i][0] - toggles[i][0] for i in range(n)]
    bz_after = [bz[i][0] - toggles[i][1] for i in range(n)]
    lamp_before = [lamp[i][0] - toggles[i][2] for i in range(n)]
    lamp_after = [lamp[i][0] - toggles[i][3] for i in range(n)]
    print(f"m4 BZ_stamp - t_before_us {fmt_stats(bz_before)}")
    print(f"m4 BZ_stamp - t_after_us {fmt_stats(bz_after)}")
    print(f"m4 LAMP_stamp - t_before_us {fmt_stats(lamp_before)}")
    print(f"m4 LAMP_stamp - t_after_us {fmt_stats(lamp_after)}")
    bz_alt = all(bz[i][1] == (1 if i % 2 == 0 else 0) for i in range(n))
    lamp_alt = all(lamp[i][1] == (1 if i % 2 == 0 else 0) for i in range(n))
    print(f"m4 BZ_values_alternate={bz_alt} LAMP_values_alternate={lamp_alt}")
    return {"n": n, "bz_before": stats(bz_before), "bz_after": stats(bz_after),
            "lamp_before": stats(lamp_before), "lamp_after": stats(lamp_after)}


def m5(directory):
    d = Path(directory)
    console = read_lines(d / "console.log")
    hdr = parse_console_records(console, "M5")
    if not hdr:
        print(f"m5 {d.name}: no M5 header")
        return {}
    fields = dict(x.split("=", 1) for x in hdr[0] if "=" in x)
    variant = fields.get("variant", d.name)
    t0 = int(fields.get("t0", "0"))
    ts = [int(r[1]) for r in parse_console_records(console, "M5T")]
    periods = [ts[i] - ts[i - 1] for i in range(1, len(ts))]
    drift = ts[-1] - t0 - 2_000_000 if ts else None
    on_grid = sum(1 for p in periods if p == 10000)
    print(f"m5 {variant}: n={len(ts)} t0={t0} last={ts[-1] if ts else None} "
          f"period_us {fmt_stats(periods)} drift_over_2s={drift} periods_eq_10000={on_grid}/{len(periods)}")
    return {"variant": variant, "n": len(ts), "period": stats(periods),
            "drift": drift, "eq_10000": on_grid}


def cost(directories):
    rows = []
    for directory in directories:
        d = Path(directory)
        tt = parse_time_txt(d / "time.txt")
        if tt:
            rows.append((d.name, tt))
            print(f"cost {d.name}: wall={tt['wall']} proc={tt['proc']} "
                  f"user={tt['user']} sys={tt['sys']} maxrss_kb={tt['maxrss_kb']}")
    if rows:
        for key in ("wall", "proc", "maxrss_kb"):
            vals = [r[1][key] for r in rows]
            print(f"cost summary {key} ({len(vals)} runs): {fmt_stats(vals)}")
    return rows


def md5(path):
    return hashlib.md5(Path(path).read_bytes()).hexdigest()


def m7(dir_a, dir_b, refs):
    paths = [Path(dir_a) / "panel.log", Path(dir_b) / "panel.log"]
    hashes = []
    for p in paths:
        h = md5(p) if p.exists() else None
        hashes.append(h)
        print(f"m7 {p}: md5={h}")
    print(f"m7 A==B: {hashes[0] == hashes[1]}")
    for i, ref in enumerate(refs):
        hp = md5(Path(ref) / "panel.log")
        print(f"m7 ref{i} {ref}: md5={hp} equal_A={hp == hashes[0]} equal_B={hp == hashes[1]}")
    return hashes


def calib(log_path):
    lines = read_lines(log_path)
    ins = [x for x in lines if re.match(r"^[0-9]+ IN ", x)][:2]
    ds = [x for x in lines if re.match(r"^[0-9]+ D ", x)][:1]
    print(f"calib IN1: {ins[0] if len(ins) > 0 else 'missing'}")
    print(f"calib IN2: {ins[1] if len(ins) > 1 else 'missing'}")
    print(f"calib D1: {ds[0] if ds else 'missing'}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("m1", "m2", "m3", "m4", "m5", "cost", "m7", "calib"))
    ap.add_argument("dirs", nargs="+")
    a = ap.parse_args(argv)
    if a.mode == "calib":
        calib(a.dirs[0])
        return 0
    if a.mode == "m1":
        return 0 if m1(a.dirs[0]) else 1
    if a.mode == "m2":
        m2(a.dirs[0])
    elif a.mode == "m3":
        m3(a.dirs)
    elif a.mode == "m4":
        m4(a.dirs[0])
    elif a.mode == "m5":
        m5(a.dirs[0])
    elif a.mode == "cost":
        cost(a.dirs)
    elif a.mode == "m7":
        m7(a.dirs[0], a.dirs[1], a.dirs[2:])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
