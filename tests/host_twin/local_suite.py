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
sys.path[:0] = [str(KIT), str(ROOT / "trusted/native"), str(ROOT / "tests/host_twin")]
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


def run(tree: Path, seed: int | None = None, level: int = 1) -> tuple[int, list[str]]:
    """Number of cases, and the failed ones."""
    cases = suite.cases(random.Random(seed), level)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        app = host_twin.assemble(tree, work, level)
        files = [s for s in host_twin.sources(app) if Path(s).name not in (("lock.c", "journal.c") if level == 1 else ("lock.c",))]
        made = subprocess.run(["gcc", "-std=gnu11", "-O1", "-Wall", "-Wextra", f"-I{app}/include", f"-I{app}/src",
                               f"-I{KIT}/labkit/native", f"-DLEVEL={level}", "-o", str(work / "producer"), str(ROOT / "trusted/native/driver.c"),
                               *files], capture_output=True, text=True)
        if made.returncode:
            return len(cases), [f"does not build: {made.stderr[-1500:]}"]
        verdict = hostjudge.judge(_NoBox(work), cases)
        return len(cases), [f"{r.id}: {r.detail}" for r in verdict.failed]


if __name__ == "__main__":
    count, failed = run(Path(sys.argv[1]), level=int((sys.argv + ["1"])[2]))
    print(f"{count - len(failed)} of {count} cases right", *failed, sep="\n")
