#!/usr/bin/env python3
"""Everything a graded run does with participant code, before a seed exists.

    participant.py FIRMWARE_DIR OUTPUT_DIR WORK_DIR

In this order: record the trusted files; build the channel firmware and run the host suite as
another user in labkit's sandbox; fetch the ELF; kill everything of that user; compare the trusted
files; have the ELF answer the host suite's calls on an emulated board (trusted/native/board.py). Exit codes: 0 go on (WORK_DIR holds channel.elf, native_suite.log and build.log); 1 the run
ends here and OUTPUT_DIR has its results.json: red build, red host suite or a changed trusted
file, the other checks "not run"; 3 the platform failed, the run is void.

PG_KEEP_GOING=1 emulates the firmware although the host suite is red. Only the mutation runs set
it: they need to see which run checks catch a fault that the suite catches as well.
"""

from __future__ import annotations

import os
import shutil
import sys
import traceback
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
TRUSTED = HERE.parent
for _p in (str(HERE), str(TRUSTED / "native"), "/opt/labkit"):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# All imports happen here, before participant code runs.
import board  # noqa: E402
import suite  # noqa: E402
import validate  # noqa: E402
from labkit import Results  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox, SandboxError  # noqa: E402

BOARD = "stm32f4_disco"
PREBUILT = Path("/opt/pg-prebuilt")
SCRIPTS = Path("/workspace/scripts")
LABKIT = Path("/opt/labkit")
SDKS = [Path(p) for p in ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk", "/opt/zephyr-venv")]

CHECKS = [{"id": i, "title": validate.CHECKS[i][2], "group": validate.CHECKS[i][0],
           "weight": validate.CHECKS[i][1], "required": True} for i in validate.CHECK_ORDER] + [validate.RUN_COMPLETES]


def make_sandbox(out: Path) -> Sandbox:
    return Sandbox(hide=[TRUSTED, PREBUILT], protect=[SCRIPTS, LABKIT, out],
                   limits=Limits(wall_s=600.0, cpu_s=600))


def new_results(level: int) -> Results:
    results = Results(validate.SCENARIO_ID, validate.SCENARIO_TITLE, variant=f"level{level}")
    results.baseline(validate.LEVEL_BASELINE[level])
    results.run_info(level=level)
    return results


def own_code(box: Any, folder: Path) -> str:
    """board.foreign() for the eight modules as they were compiled for the board."""
    folder.mkdir()
    names = [f"build/CMakeFiles/app.dir/src/{module}.c.obj" for module in suite.HEADERS]
    objects = {}
    for module, name in zip(suite.HEADERS, names):
        try:
            box.fetch(name, folder / f"{module}.o", magic=b"\x7fELF")
        except FetchError as err:
            return f"src/{module}.c: {err}"
        objects[module] = (folder / f"{module}.o").read_bytes()
    listing = box.run([board.compiler("objdump"), "-d", *names])
    if not listing.ok:
        raise board.BoardError(f"objdump ended with {listing.why()}")
    return board.foreign(objects, listing.output.decode("utf-8", "replace"))


def grade(firmware: Path, out: Path, work: Path, level: int, *, keep_going: bool = False,
          sandbox: Callable[[Path], Any] = make_sandbox, board_check: Callable[..., str] = board.check,
          trusted: tuple[list[Path], list[Path]] = ([TRUSTED, PREBUILT, SCRIPTS, LABKIT], SDKS)) -> int:
    results = new_results(level)
    manifest = Manifest.take(*trusted)
    stage = work / "stage"
    suite.stage(firmware, stage)
    log = out / "build.log"
    with sandbox(out) as box:
        box.put(stage, "app")
        build = box.run(["west", "build", "-p", "always", "-b", BOARD, "-d", "build", "app", "--",
                         f"-DUSER_CACHE_DIR={box.work}/home/zcache"])
        note = b"" if build.ok else f"\nerror: the build ended with {build.why()}\n".encode()
        log.write_bytes(build.output + note)
        shutil.copyfile(log, work / "build.log")
        results.build(build.ok, seconds=build.seconds, log_path=log)
        if not build.ok:
            return results.stop_after("build", CHECKS, out)
        try:
            box.fetch("build/zephyr/zephyr.elf", work / "channel.elf", magic=b"\x7fELF")
        except FetchError as err:
            with log.open("a", encoding="utf-8") as handle:
                handle.write(f"\nerror: {err}\n")
            results.build(False, seconds=build.seconds, log_path=log)
            return results.stop_after("build", CHECKS, out)
        beyond = own_code(box, work / "objects")
        text = suite.judge_and_record(box, stage, level, work / "judge", work / "calls.record", board.SHIFTS_MS)
    changed = manifest.changes()
    if changed:
        manifest.check(results)
        return results.stop_after("comparison of the trusted files", CHECKS, out)
    print(f"trusted inputs unchanged ({len(manifest.entries)} files)")
    ok, detail, evidence = validate.judge_native(text)
    if ok:  # the graded ELF has to give the same answers on a board (board.py)
        text = board.verdict(text, beyond or board_check(work / "channel.elf", work / "calls.record", work / "board"))
        ok, detail, evidence = validate.judge_native(text)
    (work / "native_suite.log").write_text(text)
    print(f"native: {text}", end="")
    if ok or keep_going:
        return 0
    row = CHECKS[0]
    results.check(row["id"], row["title"], False, group=row["group"], weight=row["weight"],
                  detail=detail, evidence=evidence, **validate.native_numbers(text))
    return results.stop_after("host suite", CHECKS, out)


def main(argv: list[str]) -> int:
    if len(argv) != 4:
        print(__doc__, file=sys.stderr)
        return 2
    firmware, out, work = (Path(a) for a in argv[1:])
    level = int(os.environ.get("PG_LEVEL", "2"))
    shutil.rmtree(work, ignore_errors=True)
    # The judge runs as nobody and must reach its own program; the names below are not secret.
    work.mkdir(parents=True)
    work.chmod(0o711)
    try:
        return grade(firmware, out, work, level, keep_going=os.environ.get("PG_KEEP_GOING") == "1")
    except Exception as err:  # noqa: BLE001 - the platform's failure must not grade anyone
        if not isinstance(err, (SandboxError, suite.SuiteError, board.BoardError)):
            traceback.print_exc()
        results = new_results(level)
        results.infrastructure_error(f"{type(err).__name__}: {err}")
        return results.write(out)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
