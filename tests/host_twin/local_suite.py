"""The grader's host suite without its sandbox: for the author's machine, never for a verdict."""

from __future__ import annotations

import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KIT = Path(os.environ.get("LABKIT_DIR", Path.home() / "Renode_Lab_DT-factory/factory/kit"))
sys.path[:0] = [str(KIT), str(ROOT / "trusted/native")]
import host_twin  # noqa: E402
import suite  # noqa: E402
from labkit import hostjudge  # noqa: E402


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


def failures(tree: Path, level: int, seed: int | None = None) -> list[str]:
    cases = suite.cases(level, random.Random(seed))
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        app = host_twin.assemble(tree, level, work)
        sources = [*host_twin.participant_sources(app, level), str(app / "src/gridclock.c")]
        made = subprocess.run(["gcc", "-std=gnu11", "-O1", "-Wall", "-Wextra", f"-DGS_LEVEL={level}", f"-I{app}/include",
                               f"-I{app}/src", f"-I{KIT}/labkit/native", "-o", str(work / "producer"),
                               str(ROOT / "trusted/native/driver.c"), *sources], capture_output=True, text=True)
        if made.returncode:
            return [f"does not build: {made.stderr[-1500:]}"]
        if made.stderr:
            print(made.stderr, file=sys.stderr)
        verdict = hostjudge.judge(_NoBox(work), cases)
        return [f"{r.id}: {r.detail}" for r in verdict.failed]
