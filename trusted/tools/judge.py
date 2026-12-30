#!/usr/bin/env python3
"""Judge a run (cargo.log, image.bin, plan.txt) with cargo.evaluate, beside cargo.fly's twin.

    judge.py RUNDIR [--row NAME]        NAME: a row of cargo.py ("reference" for plain smoke)
    judge.py --fly NAME [--level L] --seed N --out DIR
                                                write the twin's own run into DIR, then judge it

Void without the model's MODEL and END lines, without the image, with a plan that is not
gen_plan's of its seed, or (a Renode run: renode.log present) without the model's marker.
Prints the failed checks of both sides and the first line at which the two logs part (times,
STAMP and END left out; a crc is named by the request whose data it is).  The twin writes the
bench's data (CargoBench.Generate), not cargo.data_of's: whether a program cut after 249 bytes
still decodes depends on them.
Exit 0 pass, 1 fail, 3 void.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_plan  # noqa: E402

cargo = gen_plan.cargo
MARKER = "CARGO_BENCH_END"


def read_log(path):
    """The complete lines: a cut last line (a killed run) is not a record."""
    with open(path, encoding="ascii") as f:
        return [x.rstrip("\n") for x in f if x.endswith("\n")]


def plan_of(text):
    """cargo.draw's plan of a CLPLAN text, which must be exactly gen_plan's of its seed."""
    f = dict(x.split() for x in text.splitlines()[1:3])
    plan = cargo.draw(int(f["level"]), int(f["seed"]))
    if gen_plan.text(plan) != text:
        raise ValueError("the plan is not cargo.draw's of its level and seed")
    return plan


def evaluate(lines, image, plan):
    """(verdict, failed checks in cargo's order, {check: reason})."""
    try:
        why = cargo.evaluate(lines, image, plan)
    except (cargo.Void, ValueError, KeyError, IndexError, NameError) as e:
        return "void", (), {"void": str(e)}
    bad = tuple(c for c, w in why.items() if w)
    return ("fail" if bad else "pass"), bad, {c: why[c] for c in bad}


def judge_run(directory):
    d = Path(directory)
    try:
        plan = plan_of((d / "plan.txt").read_text(encoding="ascii"))
        lines = read_log(d / "cargo.log")
        image = (d / "image.bin").read_bytes()
    except (OSError, ValueError, KeyError) as e:
        return None, "void", (), {"void": str(e)}
    renode = d / "renode.log"
    if renode.exists() and MARKER not in renode.read_text(errors="replace"):
        return plan, "void", (), {"void": "no " + MARKER + " in renode.log"}
    return (plan,) + evaluate(lines, image, plan)


def plain(lines):
    """Lines without time, with each crc named by the request that gave its data."""
    given = {}
    out = []
    for line in lines:
        rest = line.split(" ", 1)[1]
        kind = rest.split(" ", 1)[0]
        if kind in ("STAMP", "END"):
            continue
        m = re.search(r" crc=(\d+)", rest)
        if m and m.group(1) != "0":
            if kind == "REQ":
                given[m.group(1)] = re.search(r" n=(\d+)", rest).group(1)
            rest = rest.replace(m.group(0), " crc=data-of-" + given.get(m.group(1), "none"))
        out.append(rest)
    return out


def first_difference(mine, twin):
    a, b = plain(mine), plain(twin)
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return f"line {i + 1}: run '{x}' | twin '{y}' (before: '{a[i - 1] if i else ''}')"
    if len(a) != len(b):
        longer, who = (a, "run") if len(a) > len(b) else (b, "twin")
        return f"line {min(len(a), len(b)) + 1}: only the {who} goes on: '{longer[min(len(a), len(b))]}'"
    return "none"


def write_twin(row, seed, out, level=1):
    plan = cargo.draw(level, seed)
    lines, image = twin(plan, row)
    d = Path(out)
    d.mkdir(parents=True, exist_ok=True)
    (d / "plan.txt").write_text(gen_plan.text(plan), encoding="ascii")
    (d / "cargo.log").write_text("\n".join(lines) + "\n", encoding="ascii")
    (d / "image.bin").write_bytes(image)


def bench_data(seed, n):
    """The data of write request n as CargoBench.Generate makes them (splitmix64)."""
    mask = (1 << 64) - 1
    x = (seed * 0x9E3779B97F4A7C15 + n * 0xD1B54A32D192ED03) & mask
    out = b""
    for _ in range(cargo.DATA // 8):
        x = z = (x + 0x9E3779B97F4A7C15) & mask
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & mask
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & mask
        out += (z ^ (z >> 31)).to_bytes(8, "little")
    return out


def twin(plan, row):
    """cargo.fly's run of the row, with the bench's data."""
    own, cargo.data_of = cargo.data_of, bench_data
    try:
        return cargo.fly(plan, row)
    finally:
        cargo.data_of = own


def report(directory, row):
    plan, verdict, bad, why = judge_run(directory)
    print(f"{directory}: row {row}: {verdict} [{', '.join(bad)}]")
    for check, reason in why.items():
        print(f"  {check}: {reason}")
    if plan is not None and row in cargo.policies(plan.level):
        twin_lines, twin_image = twin(plan, row)
        t_verdict, t_bad, _ = evaluate(twin_lines, twin_image, plan)
        print(f"  twin: {t_verdict} [{', '.join(t_bad)}]")
        print("  first difference: "
              + first_difference(read_log(Path(directory) / "cargo.log"), twin_lines))
    return {"pass": 0, "fail": 1, "void": 3}[verdict]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("run", nargs="?")
    ap.add_argument("--row", default="reference")
    ap.add_argument("--fly")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--level", type=int, choices=(1, 2), default=1)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    if a.fly:
        write_twin(a.fly, a.seed, a.out, a.level)
        return report(a.out, a.fly)
    return report(a.run, a.row)


if __name__ == "__main__":
    raise SystemExit(main())
