"""The grader's host suite without its sandbox: for the author's machine, never for a verdict."""

from __future__ import annotations

import random
import subprocess
import sys
import tempfile
from pathlib import Path

import host_twin
import suite
from host_twin import KIT, ROOT
from labkit import hostjudge


class _NoBox:
    def __init__(self, work: Path) -> None:
        self.work, self.procs = work, []

    def spawn(self, argv, *, limits=None, pass_fds=(), env=None, **streams):
        proc = subprocess.Popen(argv, cwd=self.work, pass_fds=pass_fds, env=env, **streams)
        self.procs.append(proc)
        return proc

    def kill(self, **_kw) -> int:
        for proc in self.procs:
            if proc.poll() is None:
                proc.kill()
        return 0


def failures(tree: Path, seed: int | None = None) -> list[str]:
    level = host_twin.level_of(tree)
    cases = suite.cases(random.Random(seed), level)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        app = host_twin.assemble(tree, work)
        # engine.c needs Zephyr: the emulated run judges it.
        sources = [s for s in host_twin.participant_sources(app) if Path(s).name != "engine.c"]
        made = subprocess.run(["gcc", "-std=gnu11", "-O1", "-Wall", "-Wextra", f"-DGARA_LEVEL={level}", f"-I{app}/include", f"-I{app}/src",
                               f"-I{KIT}/labkit/native", "-o", str(work / "producer"), str(ROOT / "trusted/native/driver.c"),
                               str(app / "src/coeffs.c"), *sources], capture_output=True, text=True)
        if made.returncode:
            return [f"does not build: {made.stderr[-1500:]}"]
        if made.stderr:
            print(made.stderr, file=sys.stderr)
        return [f"{r.id}: {r.detail}" for r in suite.explain(cases, hostjudge.judge(_NoBox(work), cases), level).failed]
