#!/usr/bin/env python3
"""Predict a run without Renode: the C firmware on the Python model of GridClock.

    host_twin.py --level 2 --seeds 1-5 reference/firmware-l2            verdict per seed
    host_twin.py --level 1 --seeds 1-5 --suite reference/firmware-l1    the host suite as well

The firmware is compiled twice: for the host suite as it is, and for the run with -D__arm__, so
that code which behaves differently on the target does so here too. What this cannot show: anything about
the C# file, Renode, Zephyr, or the ARM compiler.
"""

from __future__ import annotations

import argparse
import ctypes as c
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "trusted/model"), str(ROOT / "trusted/tools")]
import checks  # noqa: E402
from gs_plan import MS, UPPB, Plan  # noqa: E402
from gs_twin import FRAC, GridClock  # noqa: E402

NODES = 3
LOOP_NS = 40                        # redteam/loop_counter: four instructions at 100 MIPS
CFLAGS = ["-std=gnu11", "-O1", "-g", "-w", "-fPIC", "-shared", "-Wl,-z,nodelete"]


class Calls(c.Structure):
    NOW = c.CFUNCTYPE(c.c_uint64)
    STEP = c.CFUNCTYPE(None, c.c_int64)
    ADJUST = c.CFUNCTYPE(None, c.c_int32)
    RX = c.CFUNCTYPE(c.c_int, c.POINTER(c.c_uint8), c.POINTER(c.c_uint64))
    TX = c.CFUNCTYPE(c.c_uint64, c.POINTER(c.c_uint8), c.c_size_t)
    QUALITY = c.CFUNCTYPE(None, c.c_int)
    UPTIME = c.CFUNCTYPE(c.c_uint32)
    LOOPS = c.CFUNCTYPE(c.c_uint32, c.c_uint32, c.POINTER(c.c_uint64), c.POINTER(c.c_uint64))
    _fields_ = [("now", NOW), ("step", STEP), ("adjust", ADJUST), ("rx", RX), ("tx", TX), ("quality", QUALITY),
                ("uptime", UPTIME), ("loops", LOOPS), ("asymmetry", c.c_int32), ("own", c.c_uint8 * 10), ("master", c.c_uint8 * 10)]


def participant_sources(app: Path, level: int) -> list[str]:
    """Every .c file that is not one of the given ones, as grade.py takes them."""
    given = {p.name for part in ("common", f"l{level}") for p in (ROOT / "trusted/given" / part / "src").glob("*.c")}
    return [str(p) for p in sorted((app / "src").glob("*.c")) if p.name not in given]


def assemble(tree: Path, level: int, work: Path) -> Path:
    """The tree as the grader builds it: the participant's files, then the given ones on top."""
    app = work / "app"
    shutil.copytree(tree, app)
    for part in ("common", f"l{level}"):
        shutil.copytree(ROOT / "trusted/given" / part, app, dirs_exist_ok=True)
    return app


def build(tree: Path, level: int, work: Path, *, target: bool = True) -> Path:
    """The firmware as a shared object. Raises CalledProcessError with the compiler's text."""
    app = assemble(tree, level, work)
    sources = [*participant_sources(app, level), str(app / "src/pmu.c")]
    out = work / "pmu.so"
    subprocess.run(["gcc", *CFLAGS, *(["-D__arm__=1"] if target else []), f"-I{app}/include", f"-I{app}/src",
                    "-o", str(out), str(Path(__file__).with_name("shim.c")), *sources],
                   check=True, capture_output=True, text=True)
    return out


def run_node(so: Path, plan: Plan, work: Path, tick_virtual_ns: int = MS) -> GridClock:
    """One node, with a copy of the library of its own: statics must not survive into the next run.

    `tick_virtual_ns` is how long a tick of GridClock.cs lasts in Renode's time, in which instructions run.
    """
    own = work / f"pmu-{plan.seed}-{plan.node}.so"
    shutil.copy(so, own)
    lib = c.CDLL(str(own))
    clock = GridClock(plan)

    def rx(data, stamp):
        frame = clock.rx()
        if frame is None:
            return 0
        c.memmove(data, frame.data, len(frame.data))
        stamp[0] = frame.stamp & (2**64 - 1)
        return len(frame.data)

    def loops(ticks, before, after):
        """A loop of LOOP_NS a round: from the next edge of a tick to the edge `ticks` later."""
        start = clock.now()
        for i in range(ticks + 1):
            if clock.k >= clock.ticks - 1:      # the run ends inside this loop: go on at the rate of now
                left = ticks + 1 - i
                end = clock.now() + left * clock.P + left * clock.P * (clock.osc + clock.adj * UPPB) // FRAC
                break
            clock._tick()
            start = clock.now() if i == 0 else start
            end = clock.now()
        before[0], after[0] = start & (2**64 - 1), end & (2**64 - 1)
        return ticks * tick_virtual_ns // LOOP_NS

    calls = Calls(Calls.NOW(clock.now), Calls.STEP(clock.step), Calls.ADJUST(clock.set_adj), Calls.RX(rx),
                  Calls.TX(lambda data, n: clock.tx(c.string_at(data, min(n, 96)))), Calls.QUALITY(clock.set_quality),
                  Calls.UPTIME(lambda: clock.k), Calls.LOOPS(loops), plan.asymmetry, (c.c_uint8 * 10)(*plan.own),
                  (c.c_uint8 * 10)(*(plan.primary if plan.level == 1 else bytes(10))))

    def firmware(k: int) -> None:
        if k == 0:
            lib.twin_init(c.byref(calls))
        else:
            lib.pmu_wake()

    clock.run(firmware)
    own.unlink()
    return clock


def run(so: Path, level: int, seed: int, work: Path) -> list[checks.Node]:
    nodes = []
    for n in range(NODES):
        plan = Plan(seed, n, level)
        clock = run_node(so, plan, work)
        nodes.append(checks.Node(plan, clock.truth, clock.events))
    return nodes


def seeds(text: str) -> list[int]:
    first, _, last = text.partition("-")
    return list(range(int(first), int(last or first) + 1))


def suite_failures(tree: Path, level: int) -> list[str]:
    """The host suite, unboxed: the same driver and cases as in the grader. [] when all are right."""
    import local_suite

    return local_suite.failures(tree, level)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tree", type=Path)
    parser.add_argument("--level", type=int, choices=(1, 2), required=True)
    parser.add_argument("--seeds", default="1-3")
    parser.add_argument("--suite", action="store_true")
    parser.add_argument("--keep", type=Path, help="write the logs of the last seed here")
    args = parser.parse_args()
    if args.suite:
        bad = suite_failures(args.tree, args.level)
        print("native-tests", "PASS" if not bad else "FAIL " + "; ".join(bad[:4]))
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        so = build(args.tree, args.level, Path(tmp))
        for seed in seeds(args.seeds):
            nodes = run(so, args.level, seed, Path(tmp))
            findings = checks.judge(nodes)
            failed = [f for f in findings if not f.ok]
            ok &= not failed
            print(f"seed {seed}: {'PASS' if not failed else 'FAIL ' + ','.join(f.id for f in failed)}")
            for f in failed:
                print(f"    {f.id}: {f.detail} (expected {f.expected}, got {f.actual}, at {f.at})")
        if args.keep:
            args.keep.mkdir(parents=True, exist_ok=True)
            for node in nodes:
                (args.keep / f"truth-{node.plan.node}.csv").write_text("\n".join(node.truth_lines) + "\n")
                (args.keep / f"events-{node.plan.node}.log").write_text("\n".join(node.event_lines) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
