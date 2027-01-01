#!/usr/bin/env python3
"""One graded CarpatSat run, in the order of labkit's SANDBOX.md. Exit code 0 pass, 1 fail, 3 void.

    python3 -P /workspace/harness/trusted/tools/grade.py

The participant's firmware is copied into a scratch directory, given files are put back in place
and it is built as the participant user through labkit.sandbox.  Every process of that user is
dead and the trusted files are compared before the seed is drawn.  Then gen_resc.py writes the
plan pages and the Renode script for CS_SEED, Renode runs under labkit.resc.run_renode with its
end marker, labkit.completion decides whether the run came to its end, and check_run.judge reads
the two trusted logs.  No check reads a line the OBC printed.

Environment, set outside the participant's files: CS_SEED replays a draw.  CS_RUN_ANYWAY=1
runs the emulation after a red host suite (mutant packs only; results.run_info says so).
"""
from __future__ import annotations

import os
import random
import secrets
import shutil
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRUSTED = HERE.parent
sys.path[:0] = [str(TRUSTED / "tools"), str(TRUSTED / "model"), str(TRUSTED / "native"), os.environ.get("LABKIT_DIR", "/opt/labkit")]

import checks  # noqa: E402
import gen_resc  # noqa: E402
import suite  # noqa: E402
from labkit import Results, completion  # noqa: E402
from labkit.hostjudge import build_producer  # noqa: E402
from suite import judge, not_built  # noqa: E402
from labkit.resc import run_renode  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox, SandboxError  # noqa: E402

WORKSPACE = Path("/workspace")
FIRMWARE = WORKSPACE / "firmware"
SEED_TREE = WORKSPACE / "firmware_seed"
OUT = WORKSPACE / "output"
WORK = Path("/tmp/carpatsat")
HARNESS_ROOT = TRUSTED.parent  # /workspace/harness in the image
SCRIPTS = WORKSPACE / "scripts"
QUICK = ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk", "/opt/zephyr-venv")
BOARD = "stm32f4_disco"
# Three times the dearest accepted design of the matrix of record (~/lab-runs/cs19mx, kit 1.8.0),
# rounded up to the next 10 s: level 1 alt4_hk_be32@s2 104.1 s, level 2 early_threshold@s3 157.9 s.
CPU_BUDGET_S = {1: 320.0, 2: 480.0}
WALL_LIMIT_S = {1: 500.0, 2: 800.0}
# The share of the virtual time the participant's processor may be busy, from the start of the run to a mark.
BUSY_LIMIT = 0.6
SCENARIO = "carpatsat"
TITLE = "CarpatSat: the on-board computer of a student CubeSat"
PARTICIPANTS = r"obc"
LEVEL2_OWN = {"planner.c", "record.c", "fault.c"}

HINTS = {
    "hk-packets": "The header is big-endian and its length field counts data bytes minus one; the 14-bit count wraps.",
    "hk-truth": "A housekeeping packet must carry the newest report of each unit, not a frozen one.",
    "commands-accepted": "Every telecommand sent by the ground gets an ACK with its counter within 250 ms.",
    "commands-refused": "Check length, APID, MAC, counter (last + 1 to last + 64) and opcode in that order; a refused code uses its counter.",
    "safe-mode": "SAFE below 40.0 % reported charge, leave SAFE only by SET_MODE DETUMBLE at 55.0 % or more.",
    "mode-logic": "NOMINAL after ten consecutive reports below 2.00 deg/s, DETUMBLE after three above 5.00; switches follow the table.",
    "bus-discipline": "Send only 0x200, 0x310 and 0x311, keep the 0x200 keepalive at least every 700 ms, and stay below 60 frames/s.",
    "energy-floor": "Keep a reserve above the floor plus one eclipse before you switch the payload on: 8 to 24 points if you predict the charge with the payload off, 4 to 18 with it running, 2 to 10 for a fixed threshold.",
    "payload-yield": "Run the payload as early as the charge allows; 30 % of the best schedule is required.",
    "power-cut": "Write both record copies with the next state before the packet that shows it leaves.",
    "latch-up": "Three consecutive reports above 4.0 W is a latch-up (6.4 W): payload off for 2 s; 4.5 W inrush and 4.0 W are normal.",
    "adcs-recovery": "Switch the ADCS off for 1 s when no rate report arrives for 500 ms.",
}


def assemble(level: int, work: Path) -> Path:
    """The participant's tree with the harness-owned given files put back in place."""
    source = FIRMWARE if (FIRMWARE / "CMakeLists.txt").is_file() else SEED_TREE
    app = work / "app"
    shutil.copytree(source, app, symlinks=True, ignore=shutil.ignore_patterns("build", ".git"))
    given = TRUSTED / "given"
    for folder in ("include", "src"):
        for path in sorted((given / folder).rglob("*")):
            if not path.is_file():
                continue
            if folder == "src" and level == 2 and path.name in LEVEL2_OWN:
                continue
            if folder == "src" and path.name not in ("main.c", "bench.c", "crc32.c", "hmac_sha256.c",
                                                       "planner.c", "record.c", "fault.c"):
                continue
            target = app / "include" if folder == "include" else app / "src"
            target = target / path.relative_to(given / folder)
            if target.is_symlink() or target.exists():
                target.unlink()
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
    return app


def record_finding(results: Results, level: int, found: checks.Finding) -> None:
    group, *weights, title, _reqs = checks.TABLE[found.id]
    weight = weights[level - 1]
    failed = not found.ok
    results.check(
        found.id, title, found.ok, group=group, weight=weight, detail=found.detail,
        expected=found.expected if failed else "",
        actual=found.actual if failed else "",
        at=found.at if failed else None,
        hint=HINTS.get(found.id, "") if failed else "",
        see="SPEC section 3 and 5" if failed else "",
    )
    for name, worst, unit, sense, limit in found.metrics:
        results.metric(name, worst, unit=unit, group=group,
                       target=f"{'<=' if sense == 'max' else '>='} {limit:g}")


def record_run_checks(results: Results, out: Path, level: int, output_dir: Path) -> int:
    """Judge an output directory and map its requirements onto the check table.  Returns the
    verdict exit code: 0 pass, 1 fail, 3 void."""
    problems, findings = checks.judge_output(out)
    if problems:
        text = "; ".join(problems)
        results.infrastructure_error(text, events=problems[:5])
        results.not_judged(checks.table(level), "not judged: the run could not be judged")
        return results.write(output_dir)
    for ident in checks.RUN_CHECKS:
        if checks.TABLE[ident][level]:
            record_finding(results, level, findings[ident])
    return results.write(output_dir)


def judge_output(out: Path, level: int, output_dir: Path | None = None) -> tuple[int, Results]:
    """Pure mapping of one output directory through check_run.py and the check table (no
    sandbox, no Renode): what tests/ uses for a native flight's directory."""
    results = Results(SCENARIO, TITLE, variant=f"level-{level}")
    target = output_dir if output_dir is not None else out / "graded"
    code = record_run_checks(results, out, level, target)
    return code, results


def emulate(results: Results, level: int, seed: int) -> int | None:
    """Renode, its ending, and the judge.  An exit code when the run ends early."""
    obc = WORK / "obc.elf"
    bus = TRUSTED / "prebuilt" / "bus.elf"
    radio = TRUSTED / "prebuilt" / "radio.elf"
    resc = gen_resc.generate(seed, level, WORK, obc_elf=obc, bus_elf=bus, radio_elf=radio)
    run = run_renode(resc, WORK / "renode.log", timeout_s=WALL_LIMIT_S[level],
                     cpu_budget_s=CPU_BUDGET_S[level], busy_limit=BUSY_LIMIT)
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("bus.log", "radio.log", "driver.log", "obc.log", "renode.log", "plan.json"):
        path = WORK / name
        if path.is_file():
            shutil.copyfile(path, OUT / name)
    for name, label in (("bus.log", "bus node log"), ("radio.log", "radio and ground log"),
                        ("renode.log", "Renode"), ("obc.log", "what your firmware printed")):
        if (OUT / name).is_file():
            results.log(label, OUT / name, tail_lines=60 if name == "renode.log" else 200)
    slices = {"renode_busy": run.get("busy"), "renode_busy_last": run.get("busy_last"),
              "renode_slice_cpu": run.get("slice_cpu"), "renode_open_cpu": run.get("open_cpu"),
              "renode_slice_busy": run.get("slice_busy")}
    results.run_info(seed=seed, level=level, renode_exit=run["exit_code"],
                     renode_wall_seconds=run["wall_seconds"], renode_cpu_seconds=run["cpu_seconds"],
                     renode_busy_limit=BUSY_LIMIT,
                     **{key: value for key, value in slices.items() if value is not None})
    print(f"renode: {run}")
    trusted = [
        completion.TrustedLog("bus log", WORK / "bus.log", end=r"\d+ END txerr=", boot=r"\d+ BOOT node=bus "),
        # The bus node logs EPS by its own timer (EPS_PERIOD_MS=100 ms, trusted/node/bus/src/main.c:32)
        # at every next_eps deadline from the plan's phase whatever the firmware sends (:236, :406,
        # :443, :534-535); bus.log timestamps are milliseconds (unit_s=1e-3). In the whole reference
        # run cs04/ref/output/cs_out/s1 bus.log the last stamp is `123975 EPS id=0x100` and run.json
        # planned_seconds is 124.3 s: 0.325 s before the planned end, plus two 0.1 s periods gives
        # within_s=0.525 s.
        completion.TrustedLog("bus log clock", WORK / "bus.log", stamp=r"^(\d+) EPS id=0x100 ",
                              within_s=0.525, unit_s=1e-3, boot=r"\d+ BOOT node=bus "),
        completion.TrustedLog("radio log", WORK / "radio.log", end=r"\d+ END txerr=", boot=r"\d+ BOOT node=radio "),
    ]
    ended = completion.judge(run, trusted, participants=PARTICIPANTS).stop(results, checks.table(level), OUT)
    if ended is not None:
        return ended
    problems, findings = checks.judge_output(WORK)
    if problems:
        results.infrastructure_error("; ".join(problems), events=problems[:5])
        results.not_judged(checks.table(level), "not judged: the run could not be judged")
        return results.write(OUT)
    for ident in checks.RUN_CHECKS:
        if checks.TABLE[ident][level]:
            record_finding(results, level, findings[ident])
    return None


def participant_steps(results: Results, level: int, app: Path, cases: list, run_anyway: bool) -> str:
    """Build the firmware and run the host suite as the participant user. Returns the stage that
    was red (build, host suite, or ''), and writes the build and host-suite logs."""
    given_c = {"main.c", "bench.c", "crc32.c", "hmac_sha256.c"}
    if level == 1:
        given_c |= {"planner.c", "record.c", "fault.c"}
    mine = sorted(f"app/src/{p.name}" for p in (app / "src").glob("*.c") if p.name not in given_c)
    with Sandbox(hide=[HARNESS_ROOT, WORK], protect=[SCRIPTS, OUT]) as box:
        box.put(app, "app")
        build = box.run(["west", "build", "-p", "always", "-b", BOARD, "-d", "build", "app", "--",
                         f"-DUSER_CACHE_DIR={box.work}/home/zcache"], limits=Limits(wall_s=600.0))
        (OUT / "build.log").write_bytes(build.output)
        results.build(build.ok, seconds=build.seconds, log_path=OUT / "build.log")
        ok = build.ok
        detail = "the firmware built" if ok else next(
            (row.strip() for row in build.text.splitlines()
             if "error:" in row or "undefined reference" in row), build.why())
        if ok:
            try:
                box.fetch("build/zephyr/zephyr.elf", WORK / "obc.elf", magic=b"\x7fELF")
            except FetchError as error:
                ok, detail = False, f"the build left no usable ELF: {error}"
                results.build(False, seconds=build.seconds, log_path=OUT / "build.log")
        results.check("build", checks.TABLE["build"][3], ok, group="build", detail=detail)
        if not ok:
            return "build"
        box.give(HARNESS_ROOT / "trusted" / "native" / "host_include", "host_include")
        made = build_producer(
            box, HARNESS_ROOT / "trusted" / "native" / "driver.c", mine,
            include=["app/include", str(box.given / "host_include")],
            given=[HARNESS_ROOT / "trusted" / "given" / "include" / "obc_bench.h",
                   HARNESS_ROOT / "trusted" / "given" / "include" / "obc_modules.h",
                   HARNESS_ROOT / "trusted" / "given" / "src" / "crc32.c",
                   HARNESS_ROOT / "trusted" / "given" / "src" / "hmac_sha256.c"],
            cflags=("-std=gnu11", "-O1", "-Wall", f"-DCS_LEVEL={level}"))
        verdict = judge(box, cases) if made.ok else not_built(cases, made)
        good = verdict.check(results, "native-tests", checks.TABLE["native-tests"][3], see="Section 6",
                             hint="Each line names a call and what your function returned; the host suite is the same check the grader runs.")
        (OUT / "host_tests.log").write_text("".join(
            f"{'PASS' if r.ok else 'FAIL'} {r.id}{': ' + r.detail if r.detail else ''}\n"
            for r in verdict.results), encoding="utf-8")
    return "" if good or run_anyway else "host suite"


def main() -> int:
    level = int((HARNESS_ROOT / "level" / "LEVEL").read_text())
    results = Results(SCENARIO, TITLE, variant=f"level-{level}")
    results.baseline(checks.baseline(level))
    run_anyway = os.environ.get("CS_RUN_ANYWAY") == "1"
    results.run_info(matrix_only="CS_RUN_ANYWAY=1: a red host suite does not end this run" if run_anyway else "")
    if run_anyway:
        print("CS_RUN_ANYWAY=1: a red host suite does not end this run. For mutant matrices only.")
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html"):
        (OUT / name).unlink(missing_ok=True)
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(mode=0o700)
    table = checks.table(level)
    try:
        cases = suite.cases(level, random.SystemRandom())
        app = assemble(level, WORK)
        trusted_paths = [p for p in (HARNESS_ROOT, SCRIPTS, "/opt/labkit") if Path(p).exists()]
        quick = [p for p in QUICK if Path(p).exists()]
        manifest = Manifest.take(trusted_paths, quick=quick)
        red = participant_steps(results, level, app, cases, run_anyway)
        if not manifest.check(results):
            red = red or "comparison of the trusted files"
        if red:
            return results.stop_after(red, table, OUT)
        results.firmware(WORK / "obc.elf")
        # Drawn now, when nothing that ran for the participant is alive.
        seed = int(os.environ.get("CS_SEED") or secrets.randbelow(2**31 - 1) + 1)
        print(f"CS_SEED={seed} (replays this run)")
        code = emulate(results, level, seed)
        return results.write(OUT) if code is None else code
    except SandboxError as error:
        traceback.print_exc()
        results.infrastructure_error(f"SandboxError: {error}")
        results.not_judged(table, "not judged: the platform could not give a guarantee")
        return results.write(OUT)
    except Exception as error:  # noqa: BLE001 - the grader's own instrument failed
        traceback.print_exc()
        results.infrastructure_error(f"{type(error).__name__}: {error}")
        results.not_judged(table, "not judged: the grader failed")
        return results.write(OUT)


if __name__ == "__main__":
    raise SystemExit(main())
