#!/usr/bin/env python3
"""One graded run: build the gateway, judge its host suite, run the shift, judge the trusted logs.

    python3 -P grade.py [--firmware /workspace/firmware] [--output /workspace/output]

The order is that of labkit's SANDBOX.md. The participant's code runs only as another user inside
labkit.sandbox: first its build, then its functions as a producer of values that are judged here
(native/suite.py). Then its processes are killed, the grader's files are compared with what they
were, and only then the seed of the shift is drawn: nothing the participant built can have seen it.

Exit code 0: every check passed. 1: a check failed; after a red build or suite there is no run.
3: the run is void, the platform failed and not the firmware.

For the instructor: VG_SEED=N repeats a shift. VG_FULL=1 runs the shift although the host suite is
red; only a mutant pack sets it, and the results say so. VG_CPU_BUDGET_S lowers the processor budget.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import shutil
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any

HARNESS = Path(__file__).resolve().parent.parent
sys.path.insert(0, "/opt/labkit")
sys.path[:0] = [str(HARNESS / part) for part in ("harness", "tools", "common", "native")]

import check_gw  # noqa: E402
import gen_resc  # noqa: E402
import lab_results  # noqa: E402
import suite  # noqa: E402
import vg_uds_ref  # noqa: E402
from labkit import completion, hostjudge, resc  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox  # noqa: E402

SCRIPTS = Path("/workspace/scripts")
QUICK = ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk", "/opt/zephyr-venv")
MODULES = ("gw_e2e", "gw_cluster", "gw_doors", "vg_codec", "gw_isotp", "gw_uds")
SECONDS = 30.0
CPU_BUDGET_S = 240.0  # twice the reference; with 300 never_sleeps reached half of its plan, which is void (docs/INSTRUCTOR.md)
WALL_LIMIT_S = 900.0
NODES = {0: ("n0 (VCU)", r"N0 TX t=(\d+) "), 1: ("n1 (BMS and ABS)", r"N1 TX t=(\d+) "),
         3: ("n3 (body controller)", r"N3 TX t=(\d+) "), 4: ("n4 (tester)", r"N4 ALIVE t=(\d+)")}
# gen_resc.py runs the participant's gateway on n2; n0, n1, n3 and n4 are the trusted nodes.
PARTICIPANTS = r"n2"


def trusted_logs(logs: Path) -> list[completion.TrustedLog]:
    """Every node sends by its own timer, whatever the gateway does; its clock starts up to 50 ms late."""
    return [completion.TrustedLog(name, logs / f"n{n}.log", stamp=stamp, within_s=1.0, boot=rf"N{n} BOOT ")
            for n, (name, stamp) in NODES.items()]


def read_key_constant() -> None:
    header = HARNESS / "include/gw_seedkey_const.h"
    vg_uds_ref.KEY_CONST = int(re.search(r"0x([0-9A-Fa-f]+)", header.read_text())[1], 16)


def first_error(text: str, otherwise: str) -> str:
    return next((row.strip() for row in text.splitlines()
                 if re.search(r"error:|undefined reference|CMake Error", row)), otherwise)


def build_and_suite(box: Sandbox, firmware: Path, work: Path, out: Path, level: int, results: Any) -> tuple[bool, bool]:
    """(an ELF is in work/gw.elf, the host suite is green). Records `build` and `native-tests`."""
    source = work / "source"
    shutil.copytree(firmware, source, symlinks=True, ignore=shutil.ignore_patterns("build", ".git"))
    # The image's key constant always replaces a copy in the participant's tree.
    header = source / "include/gw_seedkey_const.h"
    if header.parent.is_symlink() or not header.parent.is_dir():
        results.build(False)
        lab_results.record(results, level, "build", False, "the firmware has no include/ directory")
        return False, False
    header.unlink(missing_ok=True)
    shutil.copyfile(HARNESS / "include/gw_seedkey_const.h", header)
    box.put(source, "app")
    build = box.run(["west", "build", "-p", "always", "-b", "stm32f4_disco", "-d", "build", "app", "--",
                     f"-DUSER_CACHE_DIR={box.work}/home/zcache"], limits=Limits(wall_s=600.0))
    (out / "build.log").write_bytes(build.output)
    problem = "" if build.ok else first_error(build.text, f"west build: {build.why()}")
    if build.ok:
        try:
            box.fetch("build/zephyr/zephyr.elf", work / "gw.elf", magic=b"\x7fELF")
        except FetchError as error:
            problem = f"the build left no usable ELF: {error}"
    results.build(not problem, seconds=build.seconds, log_path=out / "build.log")
    lab_results.record(results, level, "build", not problem, problem or "gateway Zephyr ELF built")
    if problem:
        return False, False
    results.firmware(work / "gw.elf")

    cases = suite.cases(level)
    made = hostjudge.build_producer(box, HARNESS / "native/driver.c", [f"app/src/{name}.c" for name in MODULES],
                                    include=["app/include"], cflags=("-std=gnu11", "-O1", "-Wall"))
    verdict = hostjudge.judge(box, cases) if made.ok else hostjudge.not_built(cases, made)
    (out / "host_tests.log").write_text("".join(
        f"{'PASS' if case.ok else 'FAIL'} {case.id}{': ' + case.detail if case.detail else ''}\n"
        for case in verdict.results), encoding="utf-8")
    group, weight, title = lab_results.CHECKS["native-tests"]
    verdict.check(results, "native-tests", title, group=group, weight=weight,
                  hint="host_tests.log lists every case with the call, what came back and what the rules give.")
    return True, verdict.ok


def run_shift(work: Path, seed: int, level: int) -> dict[str, Any]:
    logs = work / "logs"
    logs.mkdir()
    board, model = gen_resc.prepare_platform(logs, HARNESS / "renode/LabSTMCAN.cs")
    script = logs / "vangate.resc"
    script.write_text(gen_resc.build_script(seed, SECONDS, HARNESS / "node.elf", work / "gw.elf", logs, board, model, level))
    gen_resc.write_meta(logs, seed, SECONDS, level)
    budget = float(os.environ.get("VG_CPU_BUDGET_S") or CPU_BUDGET_S)
    # --plain with an open standard input: at end of file the monitor spins on a whole processor.
    run = resc.run_renode(script, work / "renode.log", timeout_s=WALL_LIMIT_S, cpu_budget_s=budget,
                          args=(*resc.RENODE_ARGS, "--plain"), hold_stdin=True)
    (logs / "renode.json").write_text(json.dumps(run, indent=2) + "\n")
    return run


def keep_logs(work: Path, out: Path) -> None:
    (out / "logs").mkdir(exist_ok=True)
    for path in [*(work / "logs").glob("*.log"), *(work / "logs").glob("*.json"), work / "renode.log"]:
        if path.is_file():
            shutil.copyfile(path, out / "logs" / path.name)


def judge_shift(results: Any, run: dict[str, Any], work: Path, out: Path, level: int, seed_line: str) -> int:
    """From Renode's ending and the trusted logs to the exit code."""
    table = lab_results.table(level)
    logs = work / "logs"
    results.run_info(renode_cpu_s=run["cpu_seconds"], renode_wall_s=run["wall_seconds"])
    stopped = completion.judge(run, trusted_logs(logs), participants=PARTICIPANTS).stop(results, table, out)
    if stopped is not None:
        return stopped
    judged = check_gw.check(logs, level)
    for entry in judged["items"]:
        lab_results.record_item(results, level, entry)
    try:
        lab_results.add_report_extras(results, out, logs, seed_line)
    except Exception:  # noqa: BLE001 - the charts decide nothing; odd frames must not void a verdict
        traceback.print_exc()
    return results.write(out)


def grade(firmware: Path, out: Path, level: int, work: Path) -> int:
    results = lab_results.new_results(level)
    table = lab_results.table(level)
    seed_line = ""
    try:
        read_key_constant()
        trusted = Manifest.take([HARNESS, SCRIPTS, "/opt/labkit"], quick=[path for path in QUICK if Path(path).exists()])
        if not (firmware / "CMakeLists.txt").is_file():
            problem = f"no firmware: {firmware}/CMakeLists.txt does not exist"
            results.build(False)
            lab_results.record(results, level, "build", False, problem)
            return results.stop_after("build", table, out)
        with Sandbox(hide=[HARNESS, work], protect=[SCRIPTS, out]) as box:
            built, green = build_and_suite(box, firmware, work, out, level, results)
        unchanged = trusted.check(results)
        if not built:
            return results.stop_after("build", table, out)
        if not unchanged:
            return results.stop_after("comparison of the trusted files", table, out)
        if not green and os.environ.get("VG_FULL") != "1":
            return results.stop_after("host suite", table, out)
        seed = int(os.environ.get("VG_SEED") or 0) or secrets.randbelow(0xFFFFFFFF) + 1
        seed_line = f"VanGate level {level}, shift seed {seed}; to repeat it: VG_SEED={seed}"
        print(seed_line, flush=True)
        full = os.environ.get("VG_FULL") == "1"
        results.run_info(level=level, seed=seed, virtual_seconds=SECONDS, matrix_only=(
            "VG_FULL=1: the shift runs although the host suite may be red" if full else ""))
        run = run_shift(work, seed, level)
        keep_logs(work, out)
        return judge_shift(results, run, work, out, level, seed_line)
    except Exception as error:  # noqa: BLE001 - what the participant's code does wrong is a verdict, not this
        traceback.print_exc()
        text = f"the grader failed: {type(error).__name__}: {error}"
        results.infrastructure_error(text)
        results.not_judged(table, f"not judged: {text}")
        return results.write(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--firmware", type=Path, default=Path("/workspace/firmware"))
    parser.add_argument("--output", type=Path, default=Path("/workspace/output"))
    parser.add_argument("--level", type=int, choices=lab_results.LEVELS, default=int(os.environ.get("VG_LEVEL", "3")))
    args = parser.parse_args(argv)
    args.output.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html", "build.log", "host_tests.log", "uds_transcript.txt"):
        (args.output / name).unlink(missing_ok=True)
    work = Path(tempfile.mkdtemp(prefix="vangate-"))  # mode 0700
    try:
        return grade(args.firmware, args.output, args.level, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
