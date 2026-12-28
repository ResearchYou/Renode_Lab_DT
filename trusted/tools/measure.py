#!/usr/bin/env python3
"""The numbers of step 1 (SPEC section 9 and docs/SPEC-DELTA-bn03.md) from run directories.

    measure.py q2 RUN          the measurement pod (polls-block, polls-1ms, reads, outbox)
    measure.py q3 RUN...       ring rate and counted quantities, twin beside model (rows *-plain)
    measure.py q4 RUN          the successor waits and the slot (rows l2sN-w<ms>abs|rel)
    measure.py q5 RUN...       cost of runs, from the pod's log.txt
    measure.py frames RUN...   the smoke firmware's frame counts against the model's frames
"""
import glob
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import bus  # noqa: E402
from judge import failed, read_log


def rows(run, pattern="*"):
    for path in sorted(glob.glob(f"{run}/output/output/{pattern}/bus.log")):
        d = path[: -len("/bus.log")]
        yield d, d.rsplit("/", 1)[1]


def stats(v):
    if not v:
        return "n=0"
    return f"n={len(v)} least={min(v)} median={statistics.median(v):g} most={max(v)}"


def records(d):
    return [x.split() for x in read_log(d + "/bus.log")]


def q2(run):
    for d, name in rows(run):
        rec = records(d)
        byte = [(int(b[0]) - int(a[0])) for a, b in zip(rec, rec[1:])
                if a[1] == "TX" and b[1] == "TX" and int(b[0]) - int(a[0]) < 1000]
        if name.startswith("polls"):
            react, last = [], None
            for r in rec:
                if r[1] == "TX":
                    last = int(r[0])
                elif r[1] == "RX" and last is not None:
                    react.append(int(r[0]) - last)
                    last = None
            print(f"{name}: model byte us {stats(byte)}")
            print(f"{name}: last model byte to first firmware byte us {stats(react)}")
        elif name == "reads":
            marks, taken, whole, t0, read = 0, [], [], None, None
            for r in rec:
                if r[1] == "RX" and r[2] == "aa":
                    t0 = int(r[0])
                elif r[1] == "READ":
                    read = int(r[0])
                elif r[1] == "RX" and r[2] == "bb":
                    taken.append(read - t0)
                    whole.append(int(r[0]) - t0)
                    marks += 1
            own = [int(x.split()[1]) for x in open(d + "/console.log") if x.startswith("READ_US")]
            print(f"reads: request to READ us {stats(taken)}")
            print(f"reads: request to return us {stats(whole)}")
            print(f"reads: firmware's own clock us {stats(own)}")
        elif name == "outbox":
            frames, run_ = [], []
            for r in rec:
                if r[1] == "RX":
                    run_.append(int(r[0]))
                    if len(run_) == 21:
                        frames.append(run_[-1] - run_[0])
                        run_ = []
            mark = {int(r[2]): int(r[3].split("=")[1]) for r in rec if r[1] == "MARK"}
            full = [mark[4 * i + 3] - mark[4 * i + 2] for i in range(100)]
            empty = [mark[4 * i + 3] - mark[4 * i + 2] for i in range(100, 200)]
            base = [mark[4 * i + 1] - mark[4 * i] for i in range(200)]
            own = [int(x.split()[1]) for x in open(d + "/console.log") if x.startswith("SEND_US")]
            print(f"outbox: instructions, report due {stats(full)}")
            print(f"outbox: instructions, nothing due {stats(empty)}")
            print(f"outbox: instructions, two marks alone {stats(base)}")
            print(f"send: 21 byte frame, first to last byte us {stats(frames)}")
            print(f"send: 21 byte frame, around tk_bus_send us {stats(own)}")


def q3(runs):
    keys = ("outbox_tokens", "deferred_tokens", "poll_tokens", "found_tokens")
    for run in runs:
        for d, name in rows(run, "*-plain"):
            plan = bus.load_plan(d + "/plan.json")
            out = []
            for side, lines in (("twin", read_log(d + "/bus.log")),
                                ("model", bus.fly(plan["level"], plan, "reference"))):
                frames = bus.parse(lines)[0]
                tokens = sum(f[2] != "fw" and f[3] == bus.TOKEN and f[4] == plan["ts"] and f[7]
                             for f in frames)
                result, meas, verdict = bus.evaluate(lines, plan)
                text = " ".join(f"{k}={min(meas[k])}..{max(meas[k])}" for k in keys if k in meas)
                out.append(f"  {side:5s} {verdict} tokens={tokens} a_second={tokens / plan['end'] * 1e6:.2f} {text}")
            print(name, *out, sep="\n")


def q4(run):
    cells = defaultdict(lambda: defaultdict(list))
    checks = defaultdict(set)
    for d, name in rows(run):
        cell = name.split("-")[1]
        plan = bus.load_plan(d + "/plan.json")
        result, meas, _ = bus.evaluate(read_log(d + "/bus.log"), plan)
        checks[cell].update(failed(result))
        for k in ("retry", "search", "slot"):
            cells[cell][k] += meas.get(k, [])
    for cell in sorted(cells):
        print(cell, " | ".join(f"{k} {stats(cells[cell][k])}" for k in ("retry", "search", "slot")),
              "| failed:", " ".join(sorted(checks[cell])) or "-")


def q5(runs):
    groups = defaultdict(lambda: defaultdict(list))
    for run in runs:
        text = open(run + "/log.txt").read()
        for m in re.finditer(r"RENODE (\S+) rc=(\d+) wall=([\d.]+) user=([\d.]+) sys=([\d.]+) "
                             r"maxrss_kb=(\d+) lines=(\d+) bytes=(\d+) md5=(\w+)\n.*stamp='(\d*)",
                             text):
            label, rc, wall, user, sys_, rss, lines, size, md5, stamp = m.groups()
            kind = label.split("-")[1]
            proc = round(float(user) + float(sys_), 2)
            if kind in ("plain", "again"):
                g = groups[label[:2]]
                for k, v in (("wall_s", float(wall)), ("processor_s", proc), ("maxrss_kb", int(rss)),
                             ("lines", int(lines)), ("bytes", int(size))):
                    g[k].append(v)
                g["md5 " + label.split("-")[0]].append(md5)
            else:
                virtual = int(stamp or 0) / 1e6
                per = proc / virtual if virtual else float("inf")
                print(f"{label}: rc={rc} wall={wall} processor={proc} virtual_s={virtual} "
                      f"processor_s_a_virtual_s={per:.1f}")
    for level, g in sorted(groups.items()):
        for k, v in g.items():
            if k.startswith("md5"):
                if len(v) > 1:
                    print(f"{level} {k[4:]} twice: {v} {'equal' if len(set(v)) == 1 else 'DIFFERENT'}")
            else:
                print(f"{level} {k} {stats(v)}")


def frame_counts(runs):
    for run in runs:
        for d, name in rows(run, "*-plain"):
            plan = bus.load_plan(d + "/plan.json")
            frames = [f for f in bus.parse(read_log(d + "/bus.log"))[0] if f[2] != "fw"]
            counts = [dict((k, int(v)) for k, v in (x.split("=") for x in line.split()[1:]))
                      for line in open(d + "/console.log") if line.startswith("CNT") and line.endswith("\n")]
            last = next(c for c in reversed(counts)
                        if all(abs(f[1] - c["ms"] * 1000) > 1500 for f in frames))
            before = [f for f in frames if f[1] < last["ms"] * 1000 and f[7]]
            short = sum(len(f[6]) <= 16 for f in before)
            print(f"{name}: at {last['ms']} ms firmware good={last['good']} long={last['long']}; "
                  f"model sent good={short} long={len(before) - short}")


if __name__ == "__main__":
    what, args = sys.argv[1], sys.argv[2:]
    {"q2": lambda a: q2(a[0]), "q3": q3, "q4": lambda a: q4(a[0]), "q5": q5,
     "frames": frame_counts}[what](args)
