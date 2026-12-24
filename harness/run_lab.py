#!/usr/bin/env python3
"""One graded run: build the firmware as another user, run the session in Renode, judge it.

The order is the kit's (labkit.sandbox): record the grader's own files, build as the
participant user, fetch the ELF, kill that user's processes, compare the files, and only then
draw the seed. Exit code: 0 pass, 1 fail, 3 void.

    LAB_LEVEL=3|4       the level to grade; the image sets its own
    YK_SEED=NUMBER      repeats a run; the console and results.json show the seed of every run
    YK_POWER_ON=0.1     level 3 only: seconds of each power-up instead of 1
                        (docs/INSTRUCTOR.md, "Limits and margins")
"""

from __future__ import annotations

import os
import secrets
import shutil
import signal
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import elf_guard  # noqa: E402
import lab_results  # noqa: E402
import token_script  # noqa: E402
import token_script4  # noqa: E402
from labkit import Results  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox, SandboxError  # noqa: E402

ELF = "app/build/token.elf"
MAX_ELF = 8 << 20
# A run takes about 40 s; the limit only ends a simulator that hangs.
RENODE_LIMIT_S = 240
END_MARKER = "Scenario complete"            # the last line of both .resc files
VERDICT = {0: ">>> ALL TOKEN SECURITY CHECKS PASSED <<<",
           1: ">>> SOME CHECKS FAILED <<<",
           3: ">>> THE PLATFORM COULD NOT JUDGE THIS RUN; IT DOES NOT COUNT <<<"}


@dataclass(frozen=True)
class Places:
    workspace: Path = Path("/workspace")
    run_dir: Path = Path("/tmp/yk-run")        # the .resc files name it
    labkit: Path = Path("/opt/labkit")
    renode: Path = Path("/opt/renode")

    @property
    def output(self) -> Path:
        return self.workspace / "output"

    @property
    def harness(self) -> Path:
        return self.workspace / "harness"


def clear(folder: Path) -> None:
    """The output of an earlier run must not be read as this one's. The mount itself stays."""
    folder.mkdir(parents=True, exist_ok=True)
    for path in folder.iterdir():
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()


def build(results: Results, places: Places, level: int, elf: Path, sandbox: Any) -> bool:
    """Leaves the checked ELF in `elf`. Nothing of the participant user is alive afterwards."""
    log = places.output / "build.log"
    with sandbox(hide=[places.harness, places.run_dir], protect=[places.workspace / "scripts", places.output]) as box:
        box.put(places.workspace / "firmware", "app")
        done = box.run(["make", "-C", "app", "BUILDDIR=build"], limits=Limits(wall_s=120))
        log.write_bytes(done.output)
        problem = "" if done.ok else f"make: {done.why()}"
        if done.ok:
            try:
                box.fetch(ELF, elf, magic=b"\x7fELF", max_size=MAX_ELF)
                problem = elf_guard.problem(elf.read_bytes(), level) or ""
            except FetchError as error:
                problem = str(error)
    if problem:
        with log.open("a", encoding="utf-8") as handle:
            handle.write(f"\nerror: {problem}\n")
    print(log.read_text(encoding="utf-8", errors="replace"), flush=True)
    results.build(not problem, seconds=done.seconds, log_path=log)
    return not problem


def simulate(places: Places, level: int, power_on_s: float) -> int | None:
    """Runs Renode; its exit code, or None if it hung."""
    resc = (places.harness / "renode" / lab_results.LEVELS[level].resc).read_text(encoding="utf-8")
    if level == 3:
        resc = resc.replace('RunFor "00:00:01"', f'RunFor "00:00:{power_on_s:09.6f}"')
    run_resc = places.run_dir / "run.resc"
    run_resc.write_text(resc, encoding="utf-8")
    with (places.run_dir / "console.log").open("wb") as console:
        process = subprocess.Popen(["renode", "--disable-xwt", "--console", str(run_resc)],
                                   stdin=subprocess.DEVNULL, stdout=console, stderr=subprocess.STDOUT,
                                   cwd=places.run_dir, start_new_session=True)
        try:
            return process.wait(RENODE_LIMIT_S)
        except subprocess.TimeoutExpired:
            return None
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()


def cut_short(code: int | None, console: str) -> str:
    """Why the run cannot be judged, or "". A session that Renode broke off looks like a token that
    stopped answering, and the firmware cannot end the script: it is the platform's failure."""
    if code is None:
        return f"Renode did not end within {RENODE_LIMIT_S} s"
    if code != 0 or END_MARKER not in console:
        return f"Renode ended with exit code {code} before the end of its script"
    return ""


def show_uart(path: Path) -> None:
    print("\n=== Token UART output (what your firmware printed; not graded) ===")
    if path.is_file():
        # The prefix keeps a printed line from looking like a line of the grader.
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            print(f"uart| {line}")


def run(level: int, places: Places, sandbox: Any = Sandbox) -> int:
    results = lab_results.new_results(level)
    rows = lab_results.LEVELS[level].rows()
    output, run_dir = places.output, places.run_dir
    clear(output)
    shutil.rmtree(run_dir, ignore_errors=True)
    run_dir.mkdir(mode=0o700)
    try:
        trusted = Manifest.take([places.harness, places.workspace / "scripts", places.labkit],
                                quick=[places.renode])
        print(f"=== Building the firmware (level {level}) ===", flush=True)
        if not build(results, places, level, run_dir / "token.elf", sandbox):
            return results.stop_after("build", rows, output)
        # Recorded only when it fails: the list of checks stays the one in the statement.
        if trusted.changes():
            trusted.check(results)
            return results.stop_after("comparison of the trusted files", rows, output)
    except SandboxError as error:
        lab_results.void(results, level, f"sandbox: {error}")
        return results.write(output)

    seed = int(os.environ.get("YK_SEED") or secrets.randbits(32))
    power_on_s = float(os.environ.get("YK_POWER_ON") or lab_results.POWER_ON_S)
    (run_dir / "flash_cr.log").touch()
    script = token_script4 if level == 4 else token_script
    script.write_run(seed, run_dir)
    print(f"=== Running the token in Renode (seed {seed}) ===", flush=True)
    code = simulate(places, level, power_on_s)
    print("renode was stopped: it did not end" if code is None else f"renode exit code {code}")
    show_uart(output / "token_uart.txt")
    broken = cut_short(code, (run_dir / "console.log").read_text(encoding="utf-8", errors="replace"))
    if broken:
        results.run_info(seed=seed, level=level)
        lab_results.void(results, level, broken)
    else:
        lab_results.record_run(results, level, output, run_dir, seed, power_on_s)
    for name in ("console.log", "flash_cr.log", "bench.log", "script.txt"):
        if (run_dir / name).is_file():
            shutil.copy(run_dir / name, output / name)
    results.log("token UART", output / "token_uart.txt")
    results.log("Renode log", output / "renode.log")
    results.log("build.log", output / "build.log")
    return results.write(output)


def main() -> int:
    level = int(os.environ.get("LAB_LEVEL") or 3)
    if level not in lab_results.LEVELS:
        print(f"LAB_LEVEL={level}: this image grades levels {sorted(lab_results.LEVELS)}")
        return 3
    code = run(level, Places())
    print(VERDICT[code])
    return code


if __name__ == "__main__":
    raise SystemExit(main())
