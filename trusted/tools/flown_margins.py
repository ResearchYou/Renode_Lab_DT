#!/usr/bin/env python3
"""The margins of flown runs: every MARGIN_ROWS quantity of parti.measure over all of them, its
limit and its distance from the limit, beside parti.py's own flight of the same plans.

    flown_margins.py DIR... [--row NAME]

A run is a directory with plan.json and bench.log; DIR may be a run or hold runs at any depth.
Values are microseconds. The distance is in percent of the limit (negative: past it). A run that
parti.evaluate does not pass is named and not measured. Exit 1 if a run was left out.
"""
import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_plan  # noqa: E402
import judge  # noqa: E402

parti = gen_plan.parti

# the checks' limits (parti.evaluate): quantity -> (least or None, most or None)
LIMITS = {
    "heartbeat gap": (None, parti.BEAT_LIMIT),
    "honest start after offer": (None, parti.PICK + parti.SLACK_HI),
    "answer after the plugin's own time": (None, parti.ANSWER + parti.SLACK_HI),
    "fault report after the fault": (None, parti.ANSWER + parti.SLACK_HI),
    "valve after the answer": (None, parti.FOLLOW),
    "restart after a fault": (None, parti.RESTART_MAX + parti.SLACK_HI),
    "back-off after a fault": (parti.BACKOFF_MIN - parti.SLACK_LO,
                               parti.BACKOFF_MAX + parti.SLACK_HI),
    "deadline after the start": (parti.DEADLINE_MIN - parti.SLACK_LO,
                                 parti.DEADLINE_MAX + parti.SLACK_HI),
}


def runs(dirs):
    found = set()
    for d in dirs:
        found.update(p.parent for p in Path(d).rglob("bench.log") if (p.parent / "plan.json").is_file())
    return sorted(found)


def widen(total, got):
    for name, (lo, hi) in got.items():
        a, b = total.get(name, (lo, hi))
        total[name] = (min(a, lo), max(b, hi))


def distance(limits, lo, hi):
    """Percent of the limit, the nearer side of a two-sided one and each side by name."""
    least, most = limits
    out = []
    if least is not None:
        out.append(("least", 100 * (lo - least) / least))
    if most is not None:
        out.append(("most", 100 * (most - hi) / most))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--row", default="reference", help="parti.py's design to fly beside")
    a = ap.parse_args(argv)
    flown, model, used, left = {}, {}, 0, []
    for d in runs(a.dirs):
        plan = gen_plan.from_json((d / "plan.json").read_text())
        _, (verdict, bad, _), lines = judge.judge_run(d)
        if verdict != "pass":
            left.append(f"{d}: {verdict} {' '.join(bad)}")
            continue
        used += 1
        widen(flown, parti.measure(plan, lines))
        widen(model, parti.measure(plan, parti.fly(plan, a.row)))
    print(f"runs measured {used}, left out {len(left)}")
    for line in left:
        print(f"  left out {line}")
    print("| quantity | limit | flown least | flown most | distance | model least | model most | model distance |")
    print("|---|---|---:|---:|---|---:|---:|---|")
    for name in parti.MARGIN_ROWS:
        limits = LIMITS[name]
        text = " .. ".join("-" if x is None else str(x) for x in limits)
        cells = [name, text]
        for total in (flown, model):
            if name not in total:
                cells += ["-", "-", "-"]
                continue
            lo, hi = total[name]
            cells += [str(lo), str(hi),
                      ", ".join(f"{side} {pct:.1f} %" for side, pct in distance(limits, lo, hi))]
        print("| " + " | ".join(cells) + " |")
    return 1 if left or not used else 0


if __name__ == "__main__":
    raise SystemExit(main())
