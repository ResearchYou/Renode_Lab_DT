#!/usr/bin/env python3
"""The PressGuard host suite: the participant's modules in one process, the verdict in another.

    suite.py FIRMWARE_DIR WORK_DIR        (outside the image, no other user: development, hostsim)

The suite's checks (test_gate.c, test_gate_ext.c, l1/test_gate_l1.c) are linked with rpc_proxy.c
and never with participant code; the participant's modules are linked with rpc_server.c and only
answer calls. In a graded run trusted/tools/participant.py passes a labkit Sandbox: compiler and
server then run as the participant user, the judge as nobody, and both are killed afterwards.

Writes WORK_DIR/native_suite.log: "NATIVE_SUITE passed=N failed=M rc=RC", then one line
"NATIVE_FAIL <name> file=..:line expr=.. values=.." per failed check, or "NATIVE_ERROR ..." when
the modules do not compile. PG_LEVEL=1 runs the suite of twohand.c, valvemon.c and crossmon.c;
levels 2 to 4 run the full suite. Exit code 3: the suite itself did not work (void run).
"""
from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
HEADERS = ("pg_codec", "supervision", "inputs", "twohand", "stroke", "valvemon", "crossmon", "scan")
LEVEL1 = ("twohand", "valvemon", "crossmon")
CFLAGS = ("-std=c11", "-Wall", "-Wextra", "-Werror", "-O2", "-Wno-unused-function")
JUDGE_UID = 65534  # not root, not the participant user
WALL_S = 120


class SuiteError(RuntimeError):
    """The suite's own part failed: the run is void."""


def stage(firmware: Path, target: Path) -> None:
    """Copy the firmware and put the nine trusted headers over the participant's.

    Links are copied as links and never followed: a header, or src/ itself, that is a link is
    replaced, so that no write of the grader lands outside ``target``."""
    shutil.copytree(firmware, target, symlinks=True)
    for folder, names in ((target / "include", ("pressguard",)), (target / "src", HEADERS)):
        if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
            folder.unlink()
        folder.mkdir(exist_ok=True)
        for name in names:
            path = folder / f"{name}.h"
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink(missing_ok=True)
            shutil.copyfile(HERE / "include" / f"{name}.h", path)


class LocalBox:
    """Runs the participant's half as the current user. For development only."""

    def __init__(self, folder: Path) -> None:
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        self.work = self.given = folder
        self._proc: subprocess.Popen | None = None

    def put(self, source: Path, name: str) -> Path:
        shutil.copytree(source, self.work / name, symlinks=True)
        return self.work / name

    def give(self, source: Path, name: str) -> Path:
        copy = shutil.copytree if Path(source).is_dir() else shutil.copyfile
        copy(source, self.given / name)
        return self.given / name

    def run(self, argv: list[str]) -> Any:
        done = subprocess.run(argv, cwd=self.work, capture_output=True, text=True, timeout=WALL_S)
        return type("Outcome", (), {"ok": done.returncode == 0, "text": done.stdout + done.stderr,
                                    "why": lambda _s: f"exit code {done.returncode}"})()

    def spawn(self, argv: list[str], **popen: Any) -> subprocess.Popen:
        env = {**os.environ, **popen.pop("env", {})}
        self._proc = subprocess.Popen(argv, cwd=self.work, env=env, stdin=subprocess.DEVNULL, **popen)
        return self._proc

    def kill(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            self._proc.kill()


def _first_error(text: str) -> str:
    lines = text.splitlines()
    return next((ln for ln in lines if re.search(r"error:|undefined reference", ln)), lines[0] if lines else "")


def build_judge(level: int, folder: Path) -> Path:
    """Compile the checks with the proxy. Trusted sources only."""
    tests = ["l1/test_gate_l1.c"] if level == 1 else ["test_gate.c", "test_gate_ext.c"]
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o750)
    binary = folder / "judge"
    # An answer whose bytes are no valid bool or enum would be true and false at once: trap.
    done = subprocess.run(
        ["gcc", *CFLAGS, "-fsanitize=bool,enum,bounds", "-fsanitize-undefined-trap-on-error",
         *(["-DPG_RPC_LEVEL1"] if level == 1 else []), f"-I{HERE / 'include'}", f"-I{HERE}",
         "-o", str(binary), *(str(HERE / t) for t in tests), str(HERE / "rpc_proxy.c")],
        capture_output=True, text=True)
    if done.returncode:
        raise SuiteError(f"the host suite did not compile: {_first_error(done.stderr)}")
    if os.geteuid() == 0:
        os.chown(folder, 0, JUDGE_UID)
    return binary


def judge(box: Any, staged: Path, level: int, folder: Path) -> str:
    """Build the participant's half in ``box``, run the checks against it, return the log's text."""
    def error(text: str, rc: int = 1) -> str:
        return f"NATIVE_SUITE passed=0 failed=0 rc={rc}\nNATIVE_ERROR {text}\n"

    wanted = LEVEL1 if level == 1 else HEADERS
    for module in wanted:
        if not (staged / "src" / f"{module}.c").is_file():
            return error(f"missing src/{module}.c")
    sources = sorted(p.name for p in (staged / "src").glob("*.c") if p.name != "main.c")
    if level == 1:
        sources = [n for n in sources if n[:-2] in (*LEVEL1, "pg_codec")]
    binary = build_judge(level, folder)
    box.put(staged, "suite")
    trusted = [box.give(HERE / name, name) for name in ("rpc_server.c", "rpc.h")]
    built = box.run(["gcc", *CFLAGS, *(["-DPG_RPC_LEVEL1"] if level == 1 else []), "-Isuite/include",
                     "-Isuite/src", f"-I{box.given}", "-o", "server", str(trusted[0]),
                     *(f"suite/src/{n}" for n in sources)])
    if not built.ok:
        return error(f"compile: {_first_error(built.text) or built.why()}")

    to_server, to_judge = os.pipe(), os.pipe()  # (read end, write end)
    user = {"user": JUDGE_UID, "group": JUDGE_UID, "extra_groups": []} if os.geteuid() == 0 else {}
    try:
        server = box.spawn(["./server"], pass_fds=(to_server[0], to_judge[1]),
                           env={"PG_RPC_IN": str(to_server[0]), "PG_RPC_OUT": str(to_judge[1])},
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        checks = subprocess.Popen([str(binary)], pass_fds=(to_judge[0], to_server[1]), cwd="/",
                                  env={"PG_RPC_IN": str(to_judge[0]), "PG_RPC_OUT": str(to_server[1])},
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, errors="replace", **user)
    finally:
        for fd in (*to_server, *to_judge):
            os.close(fd)
    try:
        out, err = checks.communicate(timeout=WALL_S)
    except subprocess.TimeoutExpired:
        checks.kill()
        checks.communicate()
        return error(f"your modules took more than {WALL_S} s to answer the suite")
    finally:
        box.kill()
        server.wait()
    if checks.returncode in (-signal.SIGILL, -signal.SIGTRAP):
        return error("a bool or enum your code returned holds a value of neither kind")
    total = int((HERE / ("l1/EXPECTED_TOTAL" if level == 1 else "EXPECTED_TOTAL")).read_text())
    summary = re.search(r"^SUMMARY pass=(\d+) fail=(\d+)$", out, re.M)
    if summary is None or checks.returncode not in (0, 1):
        raise SuiteError(f"the host suite ended with {checks.returncode} and no summary: {err[-300:]}")
    passed, failed = map(int, summary.groups())
    if passed + failed != total:
        raise SuiteError(f"the host suite ran {passed + failed} checks, {total} expected")
    lines = [f"NATIVE_SUITE passed={passed} failed={failed} rc={checks.returncode}"]
    failures = [ln for ln in out.splitlines() if ln.startswith("FAIL ")]
    lost = [ln for ln in failures if " expr=" not in ln]  # no answer: the same reason from here on
    lines += ["NATIVE_" + ln for ln in failures if ln not in lost[1:]]
    if lost[1:]:
        lines.append(f"NATIVE_FAIL {len(lost) - 1} later checks for the same reason")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    level = os.environ.get("PG_LEVEL", "2")
    if level not in ("1", "2", "3", "4"):
        print(f"PG_LEVEL must be 1, 2, 3 or 4: {level}", file=sys.stderr)
        return 2
    work = Path(argv[2]).resolve()
    build = work / "native_build"
    shutil.rmtree(build, ignore_errors=True)
    build.mkdir(parents=True)
    try:
        stage(Path(argv[1]), build / "stage")
        box = LocalBox(build / "participant")
        (work / "native_suite.log").write_text(judge(box, build / "stage", int(level), build / "judge"))
    except SuiteError as err:
        print(f"suite.py: {err}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
