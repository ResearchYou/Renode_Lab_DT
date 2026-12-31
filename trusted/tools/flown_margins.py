#!/usr/bin/env python3
"""Margins of flown CargoLog runs: the longest answer (limit 400 ms), erase commands (limit 250),
pages programmed (level 1: of the 256 there are), fewest free sectors seen and longest mount,
least and most over all runs of a level, with the distance from each limit in percent.

    flown_margins.py DIR...

A run is a directory with plan.txt and cargo.log; DIR may be a run or hold runs at any depth.
The free-sector count follows the reference policy's state for the plan (level 1: blank, unmarked,
not open and without live pages; level 2: unmarked, not open and without live pages).
"""
import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_plan  # noqa: E402
import judge  # noqa: E402

cargo = gen_plan.cargo

ROWS = ("longest answer us", "erase commands", "pages programmed",
        "fewest free sectors", "longest mount us")


def runs(dirs):
    found = set()
    for d in dirs:
        found.update(p.parent for p in Path(d).rglob("cargo.log")
                     if (p.parent / "plan.txt").is_file())
    return sorted(found)


def level_of(directory):
    for line in (directory / "plan.txt").read_text(encoding="ascii").splitlines():
        if line.startswith("level "):
            return int(line.split()[1])
    raise ValueError(f"{directory}: no level in plan.txt")


def flown(directory):
    """(longest answer us, erase commands, pages programmed, longest mount us) from cargo.log."""
    worst_answer, last_req = 0, 0
    erases = pages = 0
    last_boot, longest_mount = 0, 0
    for line in (directory / "cargo.log").read_text(encoding="ascii", errors="replace").splitlines():
        parts = line.split(" ", 2)
        if len(parts) < 2:
            continue
        t, kind = int(parts[0]), parts[1]
        if kind == "REQ":
            last_req = t
        elif kind == "ANS":
            worst_answer = max(worst_answer, t - last_req)
        elif kind == "ERASE":
            erases += 1
        elif kind == "PROG":
            pages += 1
        elif kind == "BOOT":
            last_boot = t
        elif kind == "READY":
            longest_mount = max(longest_mount, t - last_boot)
            last_boot = 0
    return worst_answer, erases, pages, longest_mount


def free_seen(plan):
    """The fewest free sectors the reference policy's state shows during the plan."""
    seen = [99]
    base = cargo.Fw

    class Watched(base):
        def note(self):
            # Between requests, when the next allocation decides whether to collect.
            if self.level == 1:
                n = sum(1 for s in range(cargo.SECTORS)
                        if not self.marked[s] and s != self.open and not self.live[s]
                        and self.blank[s])
            else:
                n = sum(1 for s in range(cargo.SECTORS)
                        if not self.marked[s] and s != self.open and not self.live[s])
            if n < seen[0]:
                seen[0] = n

        def mount(self):
            super().mount()
            self.note()

        def write(self, *a, **kw):
            r = super().write(*a, **kw)
            self.note()
            return r

    own_data, cargo.data_of = cargo.data_of, judge.bench_data
    cargo.Fw = Watched
    try:
        cargo.fly(plan, cargo.Policy())
    finally:
        cargo.Fw = base
        cargo.data_of = own_data
    return seen[0]


def limits(level):
    # answer 400 ms and erases 250 at level 2 (SPEC R12, R13); pages 256 at level 1
    return {
        "longest answer us": 400_000,
        "erase commands": 250,
        "pages programmed": 256 if level == 1 else None,
        "fewest free sectors": None,
        "longest mount us": None,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("dirs", nargs="+")
    a = ap.parse_args(argv)
    by_level = {1: [], 2: []}
    for d in runs(a.dirs):
        level = level_of(d)
        plan = judge.plan_of((d / "plan.txt").read_text(encoding="ascii"))
        ans, erases, pages, mount = flown(d)
        by_level.setdefault(level, []).append(
            (ans, erases, pages, free_seen(plan), mount))
    for level in sorted(by_level):
        rows = by_level[level]
        if not rows:
            continue
        print(f"level {level}: {len(rows)} runs")
        print("| quantity | least | most | limit | distance |")
        print("|---|---:|---:|---:|---|")
        lim = limits(level)
        for i, name in enumerate(ROWS):
            vals = [r[i] for r in rows]
            lo, hi = min(vals), max(vals)
            limit = lim[name]
            if limit is None:
                cells = [str(lo), str(hi), "-", "-"]
            else:
                pct = 100 * (limit - hi) / limit
                cells = [str(lo), str(hi), str(limit), f"{pct:.1f} %"]
            print("| " + " | ".join([name] + cells) + " |")
    return 0 if any(by_level.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
