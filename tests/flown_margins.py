#!/usr/bin/env python3
"""Margins of flown StreamGate runs beside the SPEC's "Margins" table: every quantity's least and
most over the runs of a level, the limit gate.evaluate judges, and the margin at the worst run.

    flown_margins.py LEVEL DIR...

A run is a directory with plan.txt, frames.txt and p.log; DIR may be a run or hold runs at any
depth. Runs of the other level are left out; a void run is named and left out. The logs are read
by judge.entries, the values, limits and senses are those gate.evaluate puts into `numbers`, and
the optional share is gate.optional_stats. Margin: (limit - worst) / limit for a maximum,
(worst - limit) / limit for a minimum.
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted" / "tools"))
import gen_plan  # noqa: E402
import judge  # noqa: E402

gate = judge.gate
SERVED = "connections served"
SHARE = "optional records share of a connection of 0.9 s or more"
MIN_SERVED = 10  # the SPEC's D4; gate.evaluate has it as a number in its reconnect check
COUNTS = (SERVED, "catch-up: records old first DATA after LOST", "catch-up: newest 16 missing records")


def runs(dirs):
    found = set()
    for d in dirs:
        found.update(p.parent for p in Path(d).rglob("frames.txt")
                     if (p.parent / "plan.txt").is_file() and (p.parent / "p.log").is_file())
    return sorted(found)


def read(run):
    """(level, capture, P log, plan) of a run, as judge.py reads it."""
    text = (run / "plan.txt").read_text(encoding="ascii")
    with open(run / "frames.txt") as frames, open(run / "p.log", errors="replace") as plog:
        capture, log, plan, _stats = judge.entries(text, frames.readlines(), plog.readlines())
    return plan.level, capture, log, plan


def margin(value, limit, sense):
    return 100 * ((value - limit) if sense == "min" else (limit - value)) / limit


def margins(level, dirs):
    """(runs judged, void runs, failed runs, {quantity: (least, most, limit, sense, margin %,
    worst run)}, shares)."""
    seen, void, failed, shares = {}, [], [], []
    count = 0
    for d in runs(dirs):
        if gen_plan.header((d / "plan.txt").read_text(encoding="ascii"))["level"] != level:
            continue
        numbers = {}
        try:
            _, capture, log, plan = read(d)
            why = gate.evaluate(capture, log, plan, numbers)
        except judge.Void as e:
            void.append((d, str(e)))
            continue
        count += 1
        bad = [check for check, reason in why.items() if reason]
        if bad:
            failed.append((d, bad))
        if why["reconnect"] is None:
            served = sum(c.expect_served and c.connect_us < plan.end_us for c in plan.conns)
            numbers[SERVED] = (served, MIN_SERVED, "min")
        shares += [(row["share"], d) for row in gate.optional_stats(capture, log, plan)]
        for name, (value, limit, sense) in numbers.items():
            seen.setdefault(name, []).append((margin(value, limit, sense), value, limit, sense, d))
    out = {}
    for name, rows in seen.items():
        room, _, limit, sense, worst = min(rows, key=lambda r: r[0])
        values = [r[1] for r in rows]
        out[name] = (min(values), max(values), limit, sense, room, worst)
    return count, void, failed, out, shares


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2 or argv[0] not in ("1", "2"):
        print("usage: flown_margins.py LEVEL DIR...", file=sys.stderr)
        return 2
    count, void, failed, rows, shares = margins(int(argv[0]), argv[1:])
    print(f"level {argv[0]}: {count} runs")
    for d, why in void:
        print(f"void, left out: {d}: {why}")
    for d, checks in failed:
        print(f"failed: {d.name}: {','.join(checks)}")
    print("| quantity | least | most | limit | margin | worst run |")
    print("|---|---:|---:|---:|---:|---|")
    for name, (least, most, limit, sense, pct, worst) in rows.items():
        word = "at least " if sense == "min" else ""
        unit = " (count)" if name in COUNTS else ""
        print(f"| {name}{unit} | {least} | {most} | {word}{limit} | {pct:.1f} % | {worst.name} |")
    if shares:
        worst_share, run = max(shares, key=lambda s: s[0])
        mean = sum(s for s, _ in shares) / len(shares)
        print(f"{SHARE}: {len(shares)} connections, mean {100 * mean:.1f} %, "
              f"most {100 * worst_share:.1f} % ({run.name}); reported, no limit")
    return 0 if count else 1


if __name__ == "__main__":
    raise SystemExit(main())
