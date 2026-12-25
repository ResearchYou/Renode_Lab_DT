#!/usr/bin/env python3
"""Predict a run without Renode: the C firmware on the Python model of the codec.

    host_twin.py --seeds 1-5 reference/firmware-l1            verdict per seed
    host_twin.py --seeds 1-5 --suite firmware                 the host suite as well

The firmware is compiled twice: for the host suite as it is, and for the run with -D__arm__, so that code
which behaves differently on the target does so here too. A call of fir_block costs WORK_US of simulated time,
measured in Renode; the other functions cost nothing. What this cannot show: anything about the C# file, Renode, Zephyr, or the ARM compiler.
"""

from __future__ import annotations

import argparse
import ctypes as c
import os
import shutil
import subprocess
import sys
import tempfile
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KIT = Path(os.environ.get("LABKIT_DIR", Path.home() / "Renode_Lab_DT-factory/factory/kit"))
sys.path[:0] = [str(ROOT / part) for part in ("trusted/model", "trusted/tools", "trusted/native", "tests/host_twin")] + [str(KIT)]
import checks  # noqa: E402
from codec_twin import MS, Codec  # noqa: E402
from gv_plan import Plan  # noqa: E402
from suite import H  # noqa: E402

GIVEN = {p.name for p in (ROOT / "trusted/given/src").glob("*.c")}
WORK_US = {1: 3120.0, 2: 3720.0}    # everything a block costs, put on fir_block (spec probe s2-probe-5)
LATENCY_US = 10.0           # interrupt entry
BOOT_US = 1300.0            # reset to codec_run: the first burst it takes part in is that of 0 or 1 ms (RUN in events.log)
CFLAGS = ["-std=gnu11", "-O1", "-g", "-w", "-fPIC"]
REACHED, STATUS, BUFFERS, RUN, DONE, GAIN = range(6)


class Request(c.Structure):
    _fields_ = [("kind", c.c_int), ("now_us", c.c_double), ("rx", c.c_void_p), ("tx", c.c_void_p), ("value", c.c_uint32)]


def level_of(tree: Path) -> int:
    """A tree with a gain is one of level 2."""
    return 2 if (tree / "src/gain.c").is_file() else 1


def assemble(tree: Path, work: Path) -> Path:
    """The tree as the grader builds it: the participant's src/, then the given files on top."""
    app = work / "app"
    shutil.copytree(tree / "src", app / "src")
    shutil.copytree(ROOT / "trusted/given", app, dirs_exist_ok=True)
    if level_of(tree) == 2:
        shutil.copytree(ROOT / "trusted/given_l2", app, dirs_exist_ok=True)
    return app


def participant_sources(app: Path) -> list[str]:
    return [str(p) for p in sorted((app / "src").glob("*.c")) if p.name not in GIVEN]


def build(tree: Path, work: Path) -> Path:
    """The firmware as a shared object. Raises CalledProcessError with the compiler's text."""
    app = assemble(tree, work)
    here = Path(__file__).parent
    out = work / "cabinet.so"
    include = [f"-I{app}/include", f"-I{app}/src", f"-I{here}"]
    # shim.c without __arm__: the C library's own headers for coroutines look at it.
    subprocess.run(["gcc", *CFLAGS, *include, "-c", str(here / "shim.c"), "-o", str(work / "shim.o")], check=True, capture_output=True, text=True)
    subprocess.run(["gcc", *CFLAGS, "-D__arm__=1", *include, "-shared", "-Wl,-z,nodelete", "-Wl,--wrap=fir_block", "-Wl,-Bsymbolic", "-o", str(out),
                    str(work / "shim.o"), str(app / "src/coeffs.c"), *participant_sources(app)], check=True, capture_output=True, text=True)
    return out


class Memory:
    def read(self, buffer: int, first: int, count: int) -> array:
        return array("h", c.string_at(buffer + 2 * first, 2 * count))

    def write(self, buffer: int, first: int, samples: array) -> None:
        c.memmove(buffer + 2 * first, samples.tobytes(), 2 * len(samples))


def run(so: Path, plan: Plan, work: Path, *, fir_us: float | None = None) -> Codec:
    """One run, with a copy of the library of its own: statics must not survive into the next."""
    own = work / f"cabinet-{plan.seed}.so"
    shutil.copy(so, own)
    lib = c.CDLL(str(own))
    lib.twin_init.argtypes = [c.c_double] * 3
    lib.twin_run.argtypes = [c.c_double, c.POINTER(Request)]
    codec = Codec(plan.capture, Memory(), lambda level: lib.twin_line(int(level)), plan.gains, plan.losses)
    lib.twin_init(fir_us or WORK_US[plan.level], LATENCY_US, BOOT_US)
    request = Request()
    for tick in range(1, codec.bursts + 1):
        while (kind := lib.twin_run(tick * MS, c.byref(request))) != REACHED:
            if kind == STATUS:
                lib.twin_answer(codec.status())
            elif kind == BUFFERS:
                codec.buffers(*(p if p and p > 0xFFFF and p % 4 == 0 else 0 for p in (request.rx, request.tx)))
            elif kind == RUN:
                codec.run()
            elif kind == GAIN:
                lib.twin_answer(codec.gain)
            else:
                codec.done(request.value, request.now_us)
        codec.burst()
    own.unlink()
    return codec


def verdict(so: Path, seed: int, work: Path, *, level: int = 1, fir_us: float | None = None) -> list[checks.Finding]:
    plan = Plan(seed, level)
    codec = run(so, plan, work, fir_us=fir_us)
    return checks.judge(plan, codec.dac, codec.events, H)


def seeds(text: str) -> list[int]:
    first, _, last = text.partition("-")
    return list(range(int(first), int(last or first) + 1))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tree", type=Path)
    parser.add_argument("--seeds", default="1-3")
    parser.add_argument("--suite", action="store_true")
    parser.add_argument("--fir-us", type=float)
    args = parser.parse_args()
    if args.suite:
        import local_suite

        bad = local_suite.failures(args.tree)
        print("native-tests", "PASS" if not bad else f"FAIL {len(bad)}: " + "; ".join(bad[:4]))
    ok = True
    with tempfile.TemporaryDirectory(dir=os.environ.get("TWIN_TMP")) as tmp:
        so = build(args.tree, Path(tmp))
        for seed in seeds(args.seeds):
            findings = verdict(so, seed, Path(tmp), level=level_of(args.tree), fir_us=args.fir_us)
            failed = [f for f in findings if not f.ok]
            ok &= not failed
            print(f"seed {seed}: {'PASS' if not failed else 'FAIL ' + ','.join(f.id for f in failed)}")
            for f in findings if not failed else failed:
                print(f"    {f.id}: {f.detail}" + (f" (expected {f.expected}, got {f.actual}, at {f.at})" if not f.ok else ""))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
