#!/usr/bin/env python3
"""The C of a firmware tree, compiled for this computer, against the front in Python.

    host_twin.py TREE [--seeds 1-5] [--level 2]    the failing checks of each seed

Predictions, not verdicts: the duration of an answer is a count of basic blocks (gcc's trace-pc), so a
branch on a digit shows, and what the ARM compiler makes of the code does not. ``__arm__`` is defined, so
code that hides behind it is seen.
"""

from __future__ import annotations

import _ctypes
import argparse
import ctypes
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "trusted" / part) for part in ("model", "tools")]
import checks  # noqa: E402
import vault_twin  # noqa: E402
from vault_plan import Plan  # noqa: E402

GIVEN = {1: ROOT / "trusted/given", 2: ROOT / "levels/2/given"}
NOT_ON_HOST = {"main.c", "hub.c"}
READ = ctypes.CFUNCTYPE(ctypes.c_uint32, ctypes.c_uint32)
WRITE = ctypes.CFUNCTYPE(None, ctypes.c_uint32, ctypes.c_uint32)


def assemble(tree: Path, work: Path, level: int = 1) -> Path:
    """A copy of the tree with the grader's given files, as grade.py makes it."""
    app = work / "app"
    shutil.copytree(tree, app)
    shutil.copytree(GIVEN[level], app, dirs_exist_ok=True)
    return app


def sources(app: Path) -> list[str]:
    return sorted(str(p) for p in (app / "src").glob("*.c") if p.name not in NOT_ON_HOST)


def build(tree: Path, work: Path, level: int = 1) -> Path:
    app = assemble(tree, work, level)
    flags = ["gcc", "-std=gnu11", "-O1", "-fPIC", "-Wall", "-Wextra"]
    subprocess.run([*flags, "-c", "-o", str(work / "shim.o"), str(ROOT / "tests/host_twin/shim.c")], check=True)
    out = work / "lock.so"
    subprocess.run([*flags, "-D__arm__", "-fsanitize-coverage=trace-pc", "-shared", f"-I{app}/include", f"-I{app}/src",
                    f"-I{ROOT}/tests/host_twin/fake", "-o", str(out), str(work / "shim.o"), *sources(app)], check=True)
    return out


class Library:
    """A firmware just after power-on: the library is loaded again, so its RAM is new."""

    def __init__(self, path: Path) -> None:
        self.path, self.lib, self.front, self.before = path, None, None, 0
        self._read = READ(lambda reg: self.front.read(reg))
        self._write = WRITE(lambda reg, value: self.front.write(reg, value))

    def work(self) -> int:
        return self.before + (self.lib.twin_blocks() if self.lib else 0)

    def __call__(self, front: vault_twin.Front) -> "Library":
        self.close()
        self.front, self.lib = front, ctypes.CDLL(str(self.path))
        self.lib.twin_blocks.restype = ctypes.c_uint64
        self.lib.lock_next_ms.restype = ctypes.c_int64
        self.lib.twin_connect(self._read, self._write)
        front.base = self.work()
        return self

    def close(self) -> None:
        if self.lib is not None:
            self.before += self.lib.twin_blocks()
            handle, self.lib = self.lib._handle, None
            _ctypes.dlclose(handle)

    def boot(self, now_ms: int) -> None:
        self.lib.lock_boot(ctypes.c_int64(now_ms))

    def entry(self, now_ms: int) -> None:
        self.lib.lock_entry(ctypes.c_int64(now_ms))

    def next_ms(self) -> int:
        return self.lib.lock_next_ms()

    def tick(self, now_ms: int) -> None:
        self.lib.lock_tick(ctypes.c_int64(now_ms))

    def lid(self, now_ms: int, is_open: int) -> None:
        self.lib.lock_lid(ctypes.c_int64(now_ms), ctypes.c_bool(is_open))


def log(library: Path, plan: Plan) -> list[str]:
    firmware = Library(library)
    try:
        return vault_twin.run(plan, firmware, firmware.work)
    finally:
        firmware.close()


def judge(library: Path, seed: int, level: int = 1) -> list[checks.Finding]:
    plan = Plan(seed, level)
    return checks.judge(checks.read(plan, log(library, plan)))


def seeds(text: str) -> list[int]:
    first, _, last = text.partition("-")
    return list(range(int(first), int(last or first) + 1))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tree", type=Path)
    parser.add_argument("--seeds", default="1-3")
    parser.add_argument("--level", type=int, default=1)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        library = build(args.tree, Path(tmp), args.level)
        for seed in seeds(args.seeds):
            for found in judge(library, seed, args.level):
                print(seed, "PASS" if found.ok else "FAIL", found.id, found.detail)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
