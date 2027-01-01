#!/usr/bin/env python3
"""Margins of flown RailLock runs: every number yard.evaluate judges, least and most over the
runs of a level, the limit, and the margin at the worst run.

    flown_margins.py LEVEL DIR...

A run is a directory with plan.txt and rail.log; DIR may be a run or hold runs at any depth.
Runs of the other level are left out; a void run is named and left out. No rule of its own: the
values, limits, senses and margins are those evaluate puts into `numbers`, which keeps of each
quantity the worst case of a run. Least and most are over those. For a window ("..., first" and
"..., last") the margin is the distance to that end as a share of the window's width.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_plan  # noqa: E402
import judge  # noqa: E402

yard = gen_plan.yard


def runs(dirs):
    found = set()
    for d in dirs:
        found.update(p.parent for p in Path(d).rglob("rail.log")
                     if (p.parent / "plan.txt").is_file())
    return sorted(found)


def margins(level, dirs):
    """(runs judged, void runs, {quantity: (least, most, limit, sense, margin %, worst run)})."""
    seen, void = {}, []
    count = 0
    for d in runs(dirs):
        plan = gen_plan.parse((d / "plan.txt").read_text(encoding="ascii"))
        if plan.level != level:
            continue
        numbers = {}
        try:
            yard.evaluate(judge.read_log(d / "rail.log"), plan, numbers)
        except yard.Void as e:
            void.append((d, str(e)))
            continue
        count += 1
        for name, (room, value, limit, sense) in numbers.items():
            seen.setdefault(name, []).append((room, value, limit, sense, d))
    out = {}
    for name, rows in sorted(seen.items()):
        room, _, limit, sense, worst = min(rows, key=lambda r: r[0])
        values = [r[1] for r in rows]
        out[name] = (min(values), max(values), limit, sense, 100 * room, worst)
    return count, void, out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2 or argv[0] not in ("1", "2"):
        print("usage: flown_margins.py LEVEL DIR...", file=sys.stderr)
        return 2
    count, void, rows = margins(int(argv[0]), argv[1:])
    print(f"level {argv[0]}: {count} runs")
    for d, why in void:
        print(f"void, left out: {d}: {why}")
    print("| quantity | least | most | limit | margin | worst run |")
    print("|---|---:|---:|---:|---:|---|")
    for name, (least, most, limit, sense, pct, worst) in rows.items():
        word = "at least " if sense == "min" else ""
        print(f"| {name} | {least} | {most} | {word}{limit} | {pct:.1f} % | {worst.name} |")
    return 0 if count else 1


if __name__ == "__main__":
    raise SystemExit(main())
