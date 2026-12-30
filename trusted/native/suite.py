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
APP = ("src/main.c", "CMakeLists.txt", "prj.conf", "app.overlay")  # given complete at every level
CFLAGS = ("-std=c11", "-Wall", "-Wextra", "-Werror", "-O2", "-Wno-unused-function",
          "-fshort-enums")  # as the Cortex-M4 ABI has it, so that the structs are the same on both (board.py)
# The participant's half: a warning about style, or one the compiler is wrong about, refuses nobody.
MODULE_CFLAGS = (*(f for f in CFLAGS if f != "-Werror"), "-Werror=implicit-function-declaration",
                 "-Werror=int-conversion", "-Werror=incompatible-pointer-types")
JUDGE_UID = 65534  # not root, not the participant user
WALL_S = 120


class SuiteError(RuntimeError):
    """The suite's own part failed: the run is void."""


def stage(firmware: Path, target: Path) -> None:
    """The tree that is built and graded: the participant's src/ and include/, with the grader's
    main.c, build files and nine headers over them. Nothing else of the participant's tree is
    there: Zephyr would take a boards/ or Kconfig from it.

    Links are copied as links and never followed: a file, or src/ itself, that is a link is
    replaced, so that no write of the grader lands outside ``target``."""
    target.mkdir(parents=True)
    given = [(HERE / "include" / "pressguard.h", "include/pressguard.h"),
             *((HERE / "include" / f"{name}.h", f"src/{name}.h") for name in HEADERS),
             *((HERE / "app" / name, name) for name in APP)]
    for name in ("src", "include"):
        source, folder = firmware / name, target / name
        if source.is_dir() and not source.is_symlink():
            shutil.copytree(source, folder, symlinks=True)
        else:
            folder.mkdir()
    for source, name in given:
        path = target / name
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)
        shutil.copyfile(source, path)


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


def judge(box: Any, staged: Path, level: int, folder: Path, record: Path | None = None,
          shifts_ms: tuple[int, ...] = (0,)) -> str:
    """Build the participant's half in ``box``, run the checks against it, return the log's text.

    ``record`` gets every call and answer. The checks run once per shift, with that many ms added to
    the time the modules see; only the first run counts, the others are there for the record."""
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
    copy = "suite1" if level == 1 else "suite"  # a fresh copy each time: the first server could write to its own
    box.put(staged, copy)
    given = box.give(HERE / "rpc_server.c", f"{copy}_server.c")
    if not (box.given / "rpc.h").exists():
        box.give(HERE / "rpc.h", "rpc.h")
    built = box.run(["gcc", *MODULE_CFLAGS, *(["-DPG_RPC_LEVEL1"] if level == 1 else []), f"-I{copy}/include",
                     f"-I{copy}/src", f"-I{box.given}", "-o", f"{copy}_server", str(given),
                     *(f"{copy}/src/{n}" for n in sources)])
    if not built.ok:
        return error(f"compile: {_first_error(built.text) or built.why()}")

    to_server, to_judge = os.pipe(), os.pipe()  # (read end, write end)
    user = {"user": JUDGE_UID, "group": JUDGE_UID, "extra_groups": []} if os.geteuid() == 0 else {}
    log = os.open(record, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600) if record else -1
    server = None
    ran: list[tuple[int, str, str]] = []  # of each run: exit code, output, errors
    try:
        server = box.spawn([f"./{copy}_server"], pass_fds=(to_server[0], to_judge[1]),
                           env={"PG_RPC_IN": str(to_server[0]), "PG_RPC_OUT": str(to_judge[1])},
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(to_judge[1])  # the judge must see the end when the server is gone
        for shift in shifts_ms:
            env = {"PG_RPC_IN": str(to_judge[0]), "PG_RPC_OUT": str(to_server[1]), "PG_RPC_SHIFT_MS": str(shift)}
            checks = subprocess.Popen([str(binary)], pass_fds=(to_judge[0], to_server[1], *([log] if record else [])),
                                      cwd="/", env={**env, **({"PG_RPC_RECORD": str(log)} if record else {})},
                                      stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      text=True, errors="replace", **user)
            try:
                out, err = checks.communicate(timeout=WALL_S)
            except subprocess.TimeoutExpired:
                checks.kill()
                checks.communicate()
                return error(f"your modules took more than {WALL_S} s to answer the suite")
            ran.append((checks.returncode, out, err))
            if checks.returncode != 0:
                break
    finally:
        for fd in (*to_server, to_judge[0], *([log] if record else [])):
            os.close(fd)
        box.kill()
        if server is not None:
            server.wait()
    code, out, err = ran[0]
    if len(ran) > 1 and code == 0 and (ran[-1][0] != 0 or len(ran) < len(shifts_ms)):
        failed_one = next((ln for ln in ran[-1][1].splitlines() if ln.startswith("FAIL ")), "no answer")
        return error(f"{shifts_ms[len(ran) - 1] / 1000:g} s after the start your modules fail what they "
                     f"pass at the start: {failed_one}")
    if code in (-signal.SIGILL, -signal.SIGTRAP):
        return error("a bool or enum your code returned holds a value of neither kind")
    total = int((HERE / ("l1/EXPECTED_TOTAL" if level == 1 else "EXPECTED_TOTAL")).read_text())
    summary = re.search(r"^SUMMARY pass=(\d+) fail=(\d+)$", out, re.M)
    if summary is None or code not in (0, 1):
        raise SuiteError(f"the host suite ended with {code} and no summary: {err[-300:]}")
    passed, failed = map(int, summary.groups())
    if passed + failed != total:
        raise SuiteError(f"the host suite ran {passed + failed} checks, {total} expected")
    lines = [f"NATIVE_SUITE passed={passed} failed={failed} rc={code}"]
    failures = [ln for ln in out.splitlines() if ln.startswith("FAIL ")]
    lost = [ln for ln in failures if " expr=" not in ln]  # no answer: the same reason from here on
    lines += ["NATIVE_" + ln for ln in failures if ln not in lost[1:]]
    if lost[1:]:
        lines.append(f"NATIVE_FAIL {len(lost) - 1} later checks for the same reason")
    return "\n".join(lines) + "\n"


def judge_and_record(box: Any, staged: Path, level: int, folder: Path, record: Path,
                     shifts_ms: tuple[int, ...]) -> str:
    """judge(), and ``record`` for board.py. The record is always the full suite's: at level 1 the open
    modules are judged by their own suite, but code that knows the board can sit in any module."""
    if level != 1:
        return judge(box, staged, level, folder, record, shifts_ms)
    text = judge(box, staged, 1, folder)
    if " rc=0\n" not in text:
        return text
    full = judge(box, staged, 2, folder.with_name(folder.name + "-full"), record, shifts_ms)
    return full if "NATIVE_ERROR" in full else text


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
