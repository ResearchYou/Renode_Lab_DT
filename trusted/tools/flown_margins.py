#!/usr/bin/env python3
"""Margins of flown SlideStage runs: every number stage.evaluate judges, least and most over the
runs of a level, the limit and the distance from it in percent of the limit at the worst run.

    flown_margins.py LEVEL DIR...

A run is a directory with plan.txt and stage.log; DIR may be a run or hold runs at any depth.
Runs of the other level are left out. No rule of its own: the numbers and limits are evaluate's.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_plan  # noqa: E402
import judge  # noqa: E402

stage = gen_plan.stage


def runs(dirs):
    found = set()
    for d in dirs:
        found.update(p.parent for p in Path(d).rglob("stage.log")
                     if (p.parent / "plan.txt").is_file())
    return sorted(found)


def room(value, limit, sense):
    return (limit - value if sense == "max" else value - limit) / limit


def margins(level, dirs):
    """(number of runs, {quantity: (least, most, limit, sense, distance %, worst run)})."""
    seen = {}
    count = 0
    for d in runs(dirs):
        plan = gen_plan.parse((d / "plan.txt").read_text(encoding="ascii"))
        if plan.level != level:
            continue
        count += 1
        numbers = {}
        stage.evaluate(judge.read_log(d / "stage.log"), plan, numbers)
        for name, (value, limit, sense) in numbers.items():
            seen.setdefault(name, []).append((value, limit, sense, d))
    out = {}
    for name, rows in seen.items():
        value, limit, sense, worst = min(rows, key=lambda r: room(*r[:3]))
        values = [r[0] for r in rows]
        out[name] = (min(values), max(values), limit, sense, 100 * room(value, limit, sense), worst)
    return count, out


def text(x):
    return f"{x:.2f}" if isinstance(x, float) else str(x)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2 or argv[0] not in ("1", "2"):
        print("usage: flown_margins.py LEVEL DIR...", file=sys.stderr)
        return 2
    count, rows = margins(int(argv[0]), argv[1:])
    print(f"level {argv[0]}: {count} runs")
    print("| quantity | least | most | limit | distance | worst run |")
    print("|---|---:|---:|---:|---:|---|")
    for name, (least, most, limit, sense, pct, worst) in rows.items():
        word = "at least " if sense == "min" else ""
        print(f"| {name} | {text(least)} | {text(most)} | {word}{text(limit)} | {pct:.1f} % | {worst.name} |")
    return 0 if count else 1


if __name__ == "__main__":
    raise SystemExit(main())
