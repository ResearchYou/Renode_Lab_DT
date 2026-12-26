"""The host suite without its sandbox: compile the trusted driver with a firmware tree's modules and
judge it with labkit.hostjudge, for the author's machine and tests (never for a verdict)."""

from __future__ import annotations

import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(os.environ.get("LABKIT_DIR", Path.home() / "Renode_Lab_DT-factory/factory/kit"))
sys.path[:0] = [str(KIT), str(ROOT / "trusted/native")]

import suite  # noqa: E402
from labkit import hostjudge  # noqa: E402

GIVEN_C = {"main.c", "bench.c", "crc32.c", "hmac_sha256.c"}


class _NoBox:
    def __init__(self, work: Path) -> None:
        self.work, self.procs = work, []

    def spawn(self, argv, *, limits=None, pass_fds=(), env=None, **streams):
        proc = subprocess.Popen(argv, cwd=self.work, pass_fds=pass_fds,
                                env={**os.environ, **(env or {})}, **streams)
        self.procs.append(proc)
        return proc

    def kill(self, **_kw) -> int:
        for proc in self.procs:
            if proc.poll() is None:
                proc.kill()
        return 0


def reference_tree(level: int, dest: Path) -> Path:
    """reference/firmware, plus reference/level2 at level 2; given files are overlaid on compile."""
    shutil.copytree(ROOT / "reference/firmware", dest / "fw")
    if level == 2:
        shutil.copytree(ROOT / "reference/level2", dest / "fw", dirs_exist_ok=True)
    return dest / "fw"


def modules(tree: Path, level: int) -> list[Path]:
    given = GIVEN_C | ({"planner.c", "record.c", "fault.c"} if level == 1 else set())
    return [tree / "src" / p.name for p in sorted((tree / "src").glob("*.c")) if p.name not in given]


def compile_producer(tree: Path, level: int, work: Path) -> Path:
    """Compile the trusted driver with the tree's modules, given headers/code in a trusted dir."""
    suite_dir = work / "suite"
    suite_dir.mkdir()
    for path in [ROOT / "trusted/native/driver.c", KIT / "labkit/native/labkit_producer.h",
                 ROOT / "trusted/given/include/obc_bench.h", ROOT / "trusted/given/include/obc_modules.h",
                 ROOT / "trusted/given/src/crc32.c", ROOT / "trusted/given/src/hmac_sha256.c"]:
        shutil.copyfile(path, suite_dir / path.name)
    out = work / "producer"
    done = subprocess.run(
        ["gcc", "-std=gnu11", "-O1", "-Wall", "-Wextra", f"-DCS_LEVEL={level}", f"-I{suite_dir}", f"-I{tree / 'include'}",
         f"-I{ROOT / 'trusted/native/host_include'}", "-o", str(out), str(suite_dir / "driver.c"),
         *map(str, modules(tree, level))], capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(done.stderr[-2000:])
    return out


def verdict(tree: Path, level: int, seed: int | None = None):
    cases = suite.cases(level, random.Random(seed))
    with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as tmp:
        work = Path(tmp)
        exe = compile_producer(tree, level, work)
        return hostjudge.judge(_NoBox(work), cases)


def failures(tree: Path, level: int, seed: int | None = None) -> list[str]:
    return [f"{r.id}: {r.detail}" for r in verdict(tree, level, seed).failed]
