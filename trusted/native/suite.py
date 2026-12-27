"""Host suite of the pure functions (SPEC section 7): its worked examples and drawn cases.

Deadlines of a case are distinct, the window rule keeps cuts at most W apart (both ends) and
trips at K, and next_index is the first index due later than now, so no case fixes a choice of
the reference. In a window that trips, the number of times kept is not asked beyond the examples.

    python3 trusted/native/suite.py [TREE] [--level 1|2]
"""
from __future__ import annotations

import os
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "trusted/model"),
                os.environ.get("LABKIT_DIR", "/opt/labkit"),
                str(Path.home() / "Renode_Lab_DT-factory/factory/kit")]
import cage  # noqa: E402
from labkit.hostjudge import Case  # noqa: E402

PERIOD_US = [p * cage.TICK_US for p in cage.EXAMPLE_PERIOD]
DEADLINE_US = [d * cage.TICK_US for d in cage.EXAMPLE_DEADLINE]


def cases(rng: random.Random, level: int = 1) -> list[Case]:
    out: list[Case] = []

    def add(name, call, args, expect):
        out.append(Case(name, call, tuple(args), expect))

    def order(name, deadline):
        add(name, "dm_order", deadline, tuple(cage.dm_order(deadline)))

    def times(name, cost, period, deadline):
        o = cage.dm_order(deadline)
        r = cage.response_times(cost, period, deadline, o)
        add(name, "response_times", [*cost, *period, *deadline, *o], (int(cage.schedulable(r)), *r))

    for i, d in enumerate((cage.EXAMPLE_DEADLINE, [40, 80, 60, 400], [200, 100, 50, 25])):
        order(f"order_worked_{i}", list(d))
    for i in range(8):
        order(f"order_{i}", rng.sample(range(2000, 600_000), 4))

    for i, c in enumerate(([5000, 5500, 7000, 13000], [5000, 9000, 7000, 13000], [12000, 5500, 7000, 13000])):
        times(f"times_worked_{i}", c, PERIOD_US, DEADLINE_US)
    for i in range(6):                            # tables as drawn, and their refused ones
        plan = cage.draw(rng.randrange(1, 10**6), 1)
        for name, t in (("good", plan.table), ("bad", plan.tables[0])):
            times(f"times_{name}_{i}", t.cost(), t.us(t.period), t.us(t.deadline))

    for i, (t0, p, n) in enumerate(((1000, 48, 0), (1000, 48, 3), (12, 400, 7))):
        add(f"tick_worked_{i}", "release_tick", [t0, p, n], cage.release_tick(t0, p, n))
    for i in range(4):
        t0, p, n = rng.randrange(1, 10**6), rng.randrange(40, 600), rng.randrange(100_000, 10**7)
        add(f"tick_{i}", "release_tick", [t0, p, n], cage.release_tick(t0, p, n))
    for i, now in enumerate((1000, 1047, 1096)):
        add(f"next_worked_{i}", "next_index", [now, 1000, 48], cage.next_index(now, 1000, 48))
    for i in range(4):
        t0, p = rng.randrange(1, 10**6), rng.randrange(40, 600)
        for edge, now in (("before", t0 - 1), ("on", t0 + 5 * p), ("after", t0 + 5 * p + 1)):
            add(f"next_{edge}_{i}", "next_index", [now, t0, p], cage.next_index(now, t0, p))
    if level < 2:
        return out

    for i, args in enumerate(((80, 160, 3), (80, 160, 4), (400, 0, 7))):
        add(f"owed_worked_{i}", "release_owed", args, int(cage.release_owed(*args)))
    for i in range(8):
        p = rng.choice((40, 72, 80, 96))
        args = (p, rng.choice((0, p, 2 * p)), rng.randrange(1000))
        add(f"owed_{i}", "release_owed", args, int(cage.release_owed(*args)))

    def window(name, w, k, times_us):
        history, want = [], []
        for t in times_us:
            history, trip = cage.window_push(history, t, w, k)
            want.append((len(history), int(trip)))
        add(name, "window_push", [w, k, *times_us], tuple(x for pair in want for x in pair))

    window("window_worked", 200_000, 3, [1_000_000, 1_050_000, 1_300_000, 1_340_000, 1_390_000])
    for i in range(4):                            # no trip before the last push; both ends included
        w, k = rng.choice((200_000, 250_000, 300_000)), rng.choice((3, 4))
        first = rng.randrange(10**6, 10**7)
        window(f"window_edge_{i}", w, k, [first + j * (w // (k - 1)) for j in range(k - 1)] + [first + w])
        window(f"window_past_{i}", w, k, [first + j * 1000 for j in range(k - 1)] + [first + w + 1])
    return out


def build(app: Path, out: Path, level: int = 1) -> Path:
    """cc of the trusted driver with the pure sources of the tree `app`."""
    native = Path(sys.modules[Case.__module__].__file__).with_name("native")
    exe = Path(out) / "producer"
    sources = [Path(app) / "src/sched_pure.c"]
    if level >= 2:
        sources.append(ROOT / "reference/l2-parts/sched_pure_l2.c")
    subprocess.run(["cc", "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror", f"-I{native}",
                    f"-I{Path(app) / 'include'}", *(["-DSUITE_L2"] if level >= 2 else []),
                    str(Path(__file__).with_name("driver.c")), *map(str, sources), "-o", str(exe)], check=True)
    return exe


def run_local(exe: Path, todo: list[Case]) -> dict[str, bool]:
    """{case id: right}. One process per case; no sandbox, so only for trusted sources."""
    result = {}
    for case in todo:
        read, write = os.pipe()
        try:
            line = f"CALL 1 {case.call} {' '.join(map(str, case.args))}\n"
            subprocess.run([str(exe)], input=line.encode(), timeout=5, pass_fds=[write],
                           env={"LABKIT_REPLY_FD": str(write)}, stdout=subprocess.DEVNULL, check=False)
            os.close(write)
            write = -1
            words = os.read(read, 1 << 16).split()
        finally:
            os.close(read)
            if write >= 0:
                os.close(write)
        want = case.expect if isinstance(case.expect, tuple) else (case.expect,)
        result[case.id] = words == [b"RET", b"1", *(str(v).encode() for v in want)]
    return result


def main(argv=None) -> int:
    import argparse
    import tempfile

    ap = argparse.ArgumentParser()
    ap.add_argument("tree", type=Path, nargs="?", default=ROOT / "reference/firmware-l1")
    ap.add_argument("--level", type=int, default=1, choices=(1, 2))
    a = ap.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        got = run_local(build(a.tree, Path(tmp), a.level), cases(random.Random(), a.level))
    bad = sorted(k for k, ok in got.items() if not ok)
    print(f"host suite level {a.level}: {len(got)} cases, {len(got) - len(bad)} passed, "
          f"failed: {', '.join(bad) or 'none'}")
    return int(bool(bad))


if __name__ == "__main__":
    raise SystemExit(main())
