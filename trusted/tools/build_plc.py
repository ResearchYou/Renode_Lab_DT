#!/usr/bin/env python3
"""Everything that runs participant code outside Renode: the firmware build and the frame-layer suite.

    python3 -P build_plc.py --firmware /workspace/firmware --work /tmp/plc --output /workspace/output

The entrypoint calls this as root, after the trusted build and before the seed is drawn. The build
and the suite run through labkit.sandbox: as another user that can write one scratch directory, with
every process killed before anything is taken out. The suite's verdict is made here, from the values
the participant's functions returned (native_test/suite.py). Then the grader's own files are compared
with what they were.

Exit code 0: <work>/plc.elf and <work>/stage.json are ready for the run. 1: a red build, suite or
comparison; results.json is written. 3: the platform failed; <work>.platform_error has one line.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import random
import sys
import traceback
from pathlib import Path
from typing import Any

sys.path.insert(0, "/opt/labkit")
from labkit.hostjudge import build_producer, judge, not_built  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox  # noqa: E402

TOOLS = Path(__file__).resolve().parent
HARNESS = TOOLS.parent
BOARD = "stm32f4_disco"
QUICK = ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk", "/opt/zephyr-venv")


def load(path: Path) -> Any:
    """A trusted module by its path; loaded before any participant code runs."""
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module
    spec.loader.exec_module(module)
    return module


def first_error(text: str, otherwise: str) -> str:
    return next((row.strip() for row in text.splitlines() if "error:" in row or "undefined reference" in row), otherwise)


def participant_steps(box: Sandbox, firmware: Path, work: Path, cases: list[Any]) -> dict[str, Any]:
    """Build, suite, ELF: what stage.json says of each step that was reached."""
    box.put(firmware, "app")
    build = box.run(["west", "build", "-p", "always", "-b", BOARD, "-d", "build", "app", "--",
                     f"-DUSER_CACHE_DIR={box.work}/home/zcache"], limits=Limits(wall_s=600.0))
    (work / "plc.build.log").write_bytes(build.output)
    stage: dict[str, Any] = {"build": {"ok": build.ok, "seconds": build.seconds,
                                       "detail": "PLC Zephyr ELF built" if build.ok
                                       else first_error(build.text, f"west build: {build.why()}")}}
    if not build.ok:
        return stage
    made = build_producer(box, HARNESS / "native_test/driver.c", ["app/src/modbus.c"], include=["app/src"],
                          cflags=("-std=gnu11", "-O1", "-Wall"))
    suite = judge(box, cases) if made.ok else not_built(cases, made)
    (work / "host_tests.log").write_text("".join(
        f"{'PASS' if case.ok else 'FAIL'} {case.id}{': ' + case.detail if case.detail else ''}\n"
        for case in suite.results), encoding="utf-8")
    detail = f"{len(suite.results) - len(suite.failed)} of {len(suite.results)} frame-layer cases right"
    if suite.failed:
        detail += "; first wrong: " + "; ".join(f"{case.id}: {case.detail}" for case in suite.failed[:3])
    stage["suite"] = {"ok": suite.ok, "detail": detail}
    if not suite.ok:
        return stage
    try:
        box.fetch("build/zephyr/zephyr.elf", work / "plc.elf", magic=b"\x7fELF")
    except FetchError as error:
        stage["build"].update(ok=False, detail=f"the build left no usable ELF: {error}")
    return stage


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--firmware", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True, help="root's work directory, made here with mode 0700")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--level", default="full")
    parser.add_argument("--uid", type=int, help="the user that owns participant processes; without it the kit picks one")
    args = parser.parse_args(argv)
    lab_results = load(TOOLS / "lab_results.py")
    cases = load(HARNESS / "native_test/suite.py").cases(random.SystemRandom())
    try:
        trusted = Manifest.take([HARNESS, HARNESS.parent / "scripts", *(p for p in ["/opt/labkit"] if Path(p).exists())],
                                quick=[path for path in QUICK if Path(path).exists()])
        with Sandbox(hide=[HARNESS, args.work], protect=[HARNESS.parent / "scripts", args.output],
                     **({} if args.uid is None else {"uid": args.uid})) as box:
            stage = participant_steps(box, args.firmware, args.work, cases)
        changed = trusted.changes()
    except Exception as error:  # noqa: BLE001 - what the participant's code does wrong is an Outcome, not this
        traceback.print_exc()
        Path(f"{args.work}.platform_error").write_text(f"the sandbox failed: {type(error).__name__}: {error}\n", encoding="utf-8")
        return 3
    stage["trusted"] = {"ok": not changed, "detail": (
        f"{len(changed)} of the grader's files differ after your build and suite: {'; '.join(changed[:5])}"
        if changed else f"{len(trusted.entries)} files of the grader are unchanged")}
    path = args.work / "stage.json"
    path.write_text(json.dumps(stage), encoding="utf-8")
    if all(step["ok"] for step in stage.values()):
        return 0
    # lab_results was loaded before participant code ran, so it still is the grader's own.
    return lab_results.main(["--stage", str(path), "--output", str(args.output), "--level", args.level,
                             "--work", str(args.work)]) or 1


if __name__ == "__main__":
    raise SystemExit(main())
