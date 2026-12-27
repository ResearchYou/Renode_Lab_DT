#!/usr/bin/env python3
"""Table of the runs in one collected pod output (uv05).

Usage: runtable.py POD_OUTPUT_DIR REF_RUN_DIR [LABEL ...]
Per run: quantum, wall s, peak KiB, lamp lines per controller, lines off the 100 us grid,
the last SMOKE STAT of each controller (uptime s / frames / crc / overrun), frames the
centre sent, and whether the five logs are byte-equal to the reference run's.
"""
import filecmp
import re
import sys
from pathlib import Path

LOGS = ["lamps0.log", "lamps1.log", "lamps2.log", "lamps3.log", "bus.log"]
STAT = re.compile(r"SMOKE STAT up=(\d+) .*frames=(\d+) crc=(\d+) skip=(\d+) ovr=(\d+)")


def edges(path: Path) -> dict:
    """lamp -> list of (t_us, level), in log order."""
    out: dict = {}
    for line in path.read_text().splitlines():
        t, lamp, level = line.split()
        out.setdefault(lamp, []).append((int(t), level))
    return out


def worst_shift(a: Path, b: Path) -> str:
    """Largest |time difference| in us between the same edges of two lamp logs, or
    'count' when one log has an edge the other has not."""
    ea, eb = edges(a), edges(b)
    if ea.keys() != eb.keys() or any([v for _, v in ea[k]] != [v for _, v in eb[k]] for k in ea):
        return "count"
    return str(max(abs(x[0] - y[0]) for k in ea for x, y in zip(ea[k], eb[k])))


def row(run: Path, ref: Path) -> str:
    resc = (run / "run.resc").read_text()
    quantum = int(re.search(r'SetGlobalQuantum "00:00:00\.(\d{6})"', resc)[1])
    time = (run / "time.txt").read_text()
    wall = re.search(r"Elapsed \(wall clock\).*: (\S+)", time)[1]
    rss = re.search(r"Maximum resident set size \(kbytes\): (\d+)", time)[1]
    lines, off, stats = [], [], []
    for i in range(4):
        lamp = (run / f"lamps{i}.log").read_text().splitlines()
        lines.append(len(lamp))
        off.append(sum(int(x.split()[0]) % 100 != 0 for x in lamp))
        found = STAT.findall((run / f"console{i}.log").read_text(errors="replace"))
        stats.append("%.1f/%s/%s/%s" % (int(found[-1][0]) / 1000, found[-1][1], found[-1][2],
                                        found[-1][4]) if found else "-")
    sent = len((run / "bus.log").read_text().splitlines())
    differ = [f for f in LOGS if not filecmp.cmp(run / f, ref / f, shallow=False)]
    equal = "yes" if not differ else "no(" + ",".join(f.split(".")[0] for f in differ) + ")"
    shift = [worst_shift(run / f, ref / f) for f in LOGS[:4]]
    return (f"| {run.name} | {quantum} | {wall} | {rss} | {' '.join(map(str, lines))} "
            f"| {' '.join(map(str, off))} | {sent} | {' '.join(stats)} | {equal} | {' '.join(shift)} |")


def main(argv):
    out, ref = Path(argv[0]), Path(argv[1])
    labels = argv[2:] or sorted(p.name for p in out.iterdir() if (p / "run.resc").exists())
    print("| run | quantum us | wall | peak KiB | lamp lines c0..c3 | off 100 us grid "
          "| sent | uptime/frames/crc/ovr c0..c3 | equal to ref "
          "| worst edge shift us c0..c3 |")
    print("|---|---:|---:|---:|---|---|---:|---|---|---|")
    for label in labels:
        print(row(out / label, ref))


if __name__ == "__main__":
    main(sys.argv[1:])
