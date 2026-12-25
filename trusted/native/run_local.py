#!/usr/bin/env python3
"""The host suite without the sandbox, for the grader's own trees on a developer's host.

    PYTHONPATH=<labkit> run_local.py TREE LEVEL [CFLAG...]
"""
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import labkit.hostjudge as hostjudge  # noqa: E402
import suite  # noqa: E402

SOURCES = ("gw_e2e", "gw_cluster", "gw_doors", "vg_codec", "gw_isotp", "gw_uds")


class HostBox:
    """What judge() needs of a Sandbox, without another user: only for trees that are trusted."""

    def __init__(self) -> None:
        self.started: list[subprocess.Popen] = []

    def spawn(self, argv, *, limits=None, env=None, pass_fds=(), **popen):
        proc = subprocess.Popen(argv, env={**(env or {})}, pass_fds=tuple(pass_fds), **popen)
        self.started.append(proc)
        return proc

    def kill(self) -> None:
        for proc in self.started:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def run(tree: Path, level: int, cflags: tuple[str, ...] = (), rng=None) -> hostjudge.Verdict:
    with tempfile.TemporaryDirectory() as work:
        exe = Path(work) / "producer"
        subprocess.run(["gcc", "-std=gnu11", "-O1", "-w", *cflags, f"-I{tree / 'include'}",
                        f"-I{Path(hostjudge.__file__).with_name('native')}", "-o", str(exe),
                        str(Path(__file__).with_name("driver.c")), *(str(tree / f"src/{s}.c") for s in SOURCES)],
                       check=True)
        return hostjudge.judge(HostBox(), suite.cases(level, rng), [str(exe)])


if __name__ == "__main__":
    verdict = run(Path(sys.argv[1]), int(sys.argv[2]), tuple(sys.argv[3:]))
    for case in verdict.failed:
        print(f"FAIL {case.id}: {case.detail}")
    print(f"{len(verdict.results) - len(verdict.failed)} of {len(verdict.results)} cases right")
    raise SystemExit(0 if verdict.ok else 1)
