#!/usr/bin/env python3
"""One graded run: build the firmware as another user, run the session in Renode, judge it.

The order is the kit's (labkit.sandbox): record the grader's own files, build as the
participant user, fetch the ELF, kill that user's processes, compare the files, and only then
draw the seed. Exit code: 0 pass, 1 fail, 3 void.

    LAB_LEVEL=2|3|4     the level to grade; the image sets its own
    YK_SEED=NUMBER      repeats a run; the console and results.json show the seed of every run
    YK_POWER_ON=0.05    level 3 only: seconds of each power-up instead of 0.1; 1 needs more than
                        the processor budget
                        (docs/INSTRUCTOR.md, "Limits and margins")
"""

from __future__ import annotations

import os
import secrets
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import elf_guard  # noqa: E402
import judge  # noqa: E402
import lab_results  # noqa: E402
import token_script  # noqa: E402
import token_script2  # noqa: E402
import token_script4  # noqa: E402
from labkit import Results  # noqa: E402
from labkit.resc import Resc, format_duration, run_renode  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox, SandboxError  # noqa: E402

ELF = "app/build/token.elf"
MAX_ELF = 8 << 20
COPIES = ("console.log", "flash_cr.log", "bench.log", "script.txt")     # from the run directory
OUTPUTS = ("results.json", "report.html", "build.log", "renode.log", "token_uart.txt", *COPIES)
# Processor seconds of Renode: five times the level 3 reference's 20. Two things bound it. A token
# that only waits through the 1 s of a level 4 session (about 57) is to be judged by its answers.
# And Renode takes 10 to 13 MB more with every second it runs a firmware that never sleeps: at 200
# processor seconds the pod is over its 2 GiB, and a killed pod has no verdict.
CPU_BUDGET_S = 100
# The wall clock only ends a simulator that hangs; such a run is void.
RENODE_LIMIT_S = 800
MAX_UART = 1 << 16      # shown on the console
MAX_LOG = 8 << 20       # kept of each evidence file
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
    """What an earlier run left must not be read as this one's. Only the grader's own files go:
    `lab batch` keeps the results of all its rows in a directory next to them."""
    folder.mkdir(parents=True, exist_ok=True)
    for path in (folder / name for name in OUTPUTS):
        if not path.is_symlink() and not path.exists():
            continue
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


def simulate(places: Places, level: int, power_on_s: float) -> dict[str, Any]:
    """Runs the level's script and says how Renode ended (labkit.resc.run_renode)."""
    text = (places.harness / "renode" / lab_results.LEVELS[level].resc).read_text(encoding="utf-8")
    planned_s = lab_results.LEVELS[level].planned_s
    if level == 3:
        text = text.replace(format_duration(lab_results.POWER_ON_S), format_duration(power_on_s))
        planned_s = judge.DUMPS * power_on_s
    script = Resc().raw(text).finish(planned_s).write(places.run_dir / "run.resc")
    return run_renode(script, places.run_dir / "console.log", timeout_s=RENODE_LIMIT_S,
                      cpu_budget_s=CPU_BUDGET_S)


def head(path: Path, size: int) -> bytes:
    with path.open("rb") as handle:
        return handle.read(size)


def show_uart(path: Path) -> None:
    print("\n=== Token UART output (what your firmware printed; not graded) ===")
    if path.is_file():
        # The prefix keeps a printed line from looking like a line of the grader.
        for line in head(path, MAX_UART).decode("utf-8", errors="replace").splitlines():
            print(f"uart| {line}")
        if path.stat().st_size > MAX_UART:
            print(f"(the first {MAX_UART} of {path.stat().st_size} bytes; the rest is in {path.name})")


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

    results.firmware(run_dir / "token.elf")
    seed = int(os.environ.get("YK_SEED") or secrets.randbits(32))
    power_on_s = float(os.environ.get("YK_POWER_ON") or lab_results.POWER_ON_S)
    (run_dir / "flash_cr.log").touch()
    {2: token_script2, 3: token_script, 4: token_script4}[level].write_run(seed, run_dir)
    print(f"=== Running the token in Renode (seed {seed}) ===", flush=True)
    ran = simulate(places, level, power_on_s)
    print(f"renode exit code {ran['exit_code']}, {ran['wall_seconds']} s, {ran['cpu_seconds']} s of processor time")
    show_uart(output / "token_uart.txt")
    for name in COPIES:
        if (run_dir / name).is_file():
            (output / name).write_bytes(head(run_dir / name, MAX_LOG))
    results.log("token UART", output / "token_uart.txt")
    results.log("Renode log", output / "renode.log")
    results.log("build.log", output / "build.log")
    results.run_info(seed=seed, level=level, cpu_seconds=ran["cpu_seconds"])
    # A log that ends early shows no mistakes, so nothing is judged before this.
    code = lab_results.ending(level, run_dir if level == 4 else output, ran).stop(results, rows, output)
    if code is not None:
        return code
    lab_results.record_run(results, level, output, run_dir, seed, power_on_s)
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
