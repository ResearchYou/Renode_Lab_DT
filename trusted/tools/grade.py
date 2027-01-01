#!/usr/bin/env python3
"""One graded TurnKeeper evaluation of one level, in the order of labkit SANDBOX.md.  Exit 0 pass, 1 fail, 3 void.

    python3 -P /workspace/harness/trusted/tools/grade.py

The level is read from harness/level/LEVEL (written by the Dockerfile). Only the participant's two
files are taken (STUDENT_FILES); every other file of the application is the harness's own copy.
They are built and the frame codec is run as the participant user (labkit.sandbox, judged by
labkit.hostjudge).  Every process of that user is dead and the trusted files are compared before
the seed is drawn.  Then one run of the seed's plan is emulated (8 virtual s at level 1, 26 at level 2)
and judged by bus.evaluate() from bus.log and the plan alone.

A firmware that never sleeps is told by its instruction count: the run is cut into ten slices and
stopped when its processor has been busy more than BUSY_LIMIT of the virtual time so far (labkit
1.11.0).  A run stopped there fails run-completes and idle.  A run stopped at its processor budget,
a constant of the level, is the firmware's when labkit.completion says so: no pace mark was read
and less than half of the plan was reached, a participant machine was busy more than half of the
time at a mark, or from some slice on every slice cost more than five times the dearest one before,
together at least half the budget (a loop that began late, for example one of resets).  Such a stop
fails run-completes.  Otherwise it fails `idle` when its load is over that check's limit and is void if
not.  A wall limit, a crash of the emulator, a build stopped at its limit or a missing trusted
event void the evaluation.

Environment, set outside the participant's files: TK_SEED=<n> flies that seed.
TK_RUN_ANYWAY=1 flies the run after a red host suite (mutant rows only; results.run_info says so).
"""
from __future__ import annotations

import os
import random
import re
import secrets
import shutil
import stat
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRUSTED = HERE.parent
KIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
if not (KIT / "labkit").is_dir():
    KIT = Path.home() / "Renode_Lab_DT-factory/factory/kit"
sys.path[:0] = [str(HERE), str(TRUSTED / "native"), str(TRUSTED / "model"), str(KIT)]

import bus  # noqa: E402
import gen_plan  # noqa: E402
import gen_resc  # noqa: E402
import judge as run_judge  # noqa: E402
import suite  # noqa: E402
import table  # noqa: E402
from labkit import Results, completion  # noqa: E402
from labkit.hostjudge import build_producer, judge, not_built  # noqa: E402
from labkit.resc import run_renode  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox, SandboxError  # noqa: E402

WORKSPACE = Path("/workspace")
FIRMWARE = WORKSPACE / "firmware"
OUT = WORKSPACE / "output"
SCRIPTS = WORKSPACE / "scripts"
HARNESS_ROOT = TRUSTED.parent  # /workspace/harness in the image
QUICK = ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk", "/opt/zephyr-venv")
BOARD = "stm32f4_disco"
SCENARIO = "stm32f4-turnkeeper"
TITLE = "TurnKeeper: a master on a token-passing bus"
STUDENT_FILES = ("src/tk_frame.c", "src/turnkeeper.c")
MAX_FILE_BYTES = 1 << 20
# Processor seconds of the run: three times the dearest accepted design measured on the labkit 1.9.0
# image (tk09-proof-l1/l2), rounded up to the next 10 s. Level 1: drop_25ms, 13.771 s -> 41.3 -> 50 s
# (3.63x; reference at most 12.538 s in tk09-final-l1). Level 2: cycle_compare, 48.375 s ->
# 145.1 -> 150 s (3.10x; reference at most 25.950 s in tk09-final-l2). EVAL_LIMIT_S 290 s leaves
# over 140 s for the build and host suite after a run of the full budget, and the run's wall limit
# stays above the budget while the evaluation is in time. Never cut by what the evaluation has
# already used.
CPU_BUDGET_S = {1: 50.0, 2: 150.0}
# The share of the virtual time the processor may be busy before the run is stopped (labkit 1.11.0).
# This scenario grades idleness itself (idle, limit half); the kit's limit only ends a firmware that
# never sleeps early and tells a slow grading machine from a slow firmware.
BUSY_LIMIT = 0.9
EVAL_LIMIT_S = 290.0        # of the 300 s: what is left after it is for judging and writing
BUILD_LIMIT_S = 150.0
STAMP = r"(\d+) STAMP"
AGAIN = "The evaluation was not judged and may be run again."


def level_of_image() -> int:
    return int((HARNESS_ROOT / "level" / "LEVEL").read_text(encoding="ascii"))


def run_limits(level: int, elapsed_s: float) -> tuple[float, float]:
    """(processor budget, wall limit) of a run that starts elapsed_s into the evaluation."""
    return CPU_BUDGET_S[level], EVAL_LIMIT_S - elapsed_s


def assemble(given_tree: Path, firmware: Path, work: Path) -> tuple[Path, str]:
    """The harness's application with the participant's two files.

    Returns the tree and "" or why a file was not taken.  No link is followed: root reads these
    files, and a link could name one the participant cannot read.
    """
    app = work / "app"
    shutil.copytree(given_tree, app, symlinks=True)
    for name in STUDENT_FILES:
        target, source = app / name, Path(firmware) / name
        target.unlink()
        try:
            for part in (source.parent, source):
                if stat.S_ISLNK(os.lstat(part).st_mode):
                    return app, f"{name}: {part.name} is a link; it must be a regular file"
            info = os.lstat(source)
        except OSError:
            return app, f"{name} is missing"
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE_BYTES:
            return app, f"{name} is not a regular file of at most 1 MiB"
        target.write_bytes(source.read_bytes())
    return app, ""


def record(results: Results, ident: str, ok: bool | None, detail: str, **more) -> None:
    row = table.BY_ID[ident]
    if ok is False:
        more.setdefault("expected", row.expected)
        more.setdefault("actual", detail)
        more.setdefault("at", [0.0])
    results.check(ident, row.title, ok, group=row.group, weight=row.weight, detail=detail, **more)


def record_trusted(results: Results, manifest: Manifest) -> bool:
    changed = manifest.changes()
    detail = (f"{len(changed)} trusted files differ: {'; '.join(changed[:5])}" if changed
              else f"{len(manifest.entries)} trusted files unchanged")
    record(results, "trusted-inputs", not changed, detail)
    return not changed


def void(results: Results, level: int, text: str, events=()) -> None:
    results.infrastructure_error(f"{text}. {AGAIN}", events=list(events))
    results.not_judged(table.table(level), "not judged: " + AGAIN)


def participant_steps(results: Results, app: Path, work: Path, cases: list, run_anyway: bool,
                      wall: dict, level: int) -> str:
    """Build the files and run the host suite as the participant user.  Returns "" to fly, the
    red stage, or "void"."""
    given = HARNESS_ROOT / "level" / "firmware"
    with Sandbox(hide=[HARNESS_ROOT, work], protect=[SCRIPTS, OUT]) as box:
        box.put(app, "app")
        build = box.run(["west", "build", "-p", "always", "-b", BOARD, "-d", "build", "app", "--",
                         f"-DUSER_CACHE_DIR={box.work}/home/zcache"], limits=Limits(wall_s=BUILD_LIMIT_S))
        wall["build"] = round(build.seconds, 1)
        (OUT / "build.log").write_bytes(build.output)
        if build.timed_out:
            void(results, level, f"the build was stopped at its limit of {BUILD_LIMIT_S:.0f} s; a build "
                 "this slow is not your doing: you cannot change how it is built")
            return "void"
        results.build(build.ok, seconds=build.seconds, log_path=OUT / "build.log")
        ok = build.ok
        detail = "your files built" if ok else next(
            (row.strip() for row in build.text.splitlines()
             if "error:" in row or "undefined reference" in row), build.why())
        if ok:
            try:
                box.fetch("build/zephyr/zephyr.elf", work / "fw.elf", magic=b"\x7fELF")
            except FetchError as error:
                ok, detail = False, f"the build left no usable ELF: {error}"
                results.build(False, seconds=build.seconds, log_path=OUT / "build.log")
        record(results, "build", ok, detail)
        if not ok:
            return "build"
        started = time.monotonic()
        made = build_producer(box, TRUSTED / "native" / "driver.c", ["app/src/tk_frame.c"],
                              include=["app/include", "app/tests/host"], given=[given / "include" / "turnkeeper.h"],
                              cflags=("-std=gnu11", "-O1", "-Wall", *(["-DSUITE_L2"] if level >= 2 else [])))
        verdict = judge(box, cases) if made.ok else not_built(cases, made)
        wall["host"] = round(time.monotonic() - started, 1)
        failed = verdict.failed
        detail = f"{len(cases) - len(failed)} of {len(cases)} cases right"
        if failed:
            detail += "; " + "; ".join(f"{r.id}: {r.detail}" for r in failed[:5])
        record(results, "host-tests", verdict.ok, detail,
               evidence=[f"{r.id}: {r.detail}" for r in failed][:12])
        (OUT / "host_tests.log").write_text("".join(
            f"{'PASS' if r.ok else 'FAIL'} {r.id}{': ' + r.detail if r.detail else ''}\n"
            for r in verdict.results), encoding="utf-8")
    return "" if verdict.ok or run_anyway else "host suite"


def where(reason: str) -> tuple[str, int]:
    """bus.evaluate's "t=<us> text": the text, and the time to look for in bus.log (0: the whole run)."""
    found = re.fullmatch(r"t=(\d+) (.*)", reason, re.S)
    return (found[2], int(found[1])) if found else (reason, 0)


def record_run(results: Results, seed: int, verdicts: dict, level: int) -> None:
    for check in table.run_checks(level):
        if check in ("run-completes", "idle"):     # recorded by record_completes and record_idle
            continue
        reason = verdicts[check]
        if reason:
            text, t = where(reason)
            detail = f"seed {seed}: {text}" + (f". Look at bus.log {t}." if t else ".")
            record(results, check, False, detail, evidence=[detail], at=[t / 1e6])
        else:
            record(results, check, True, f"passed with seed {seed}")


def record_idle(results: Results, seed: int, load: tuple, at_s: float) -> bool:
    """The check `idle` from judge.load's figures; returns whether it passed."""
    executed, possible, seconds = load
    share = executed / possible
    results.run_info(load=round(share, 4))
    figures = (f"your node executed {executed} of the {possible} instructions a never-idle processor "
               f"executes in the {seconds:.1f} s simulated")
    ok = share <= run_judge.LOAD_LIMIT
    if ok:
        record(results, "idle", True, f"seed {seed}: {figures} ({share:.0%}), the limit is half")
    else:
        detail = f"seed {seed}: {figures}, the limit is half: wait in a blocking call or a sleep, not in a loop"
        record(results, "idle", False, detail, evidence=[detail], at=[at_s])
    return ok


def draw_seed() -> int:
    if os.environ.get("TK_SEED"):
        return int(os.environ["TK_SEED"])
    return secrets.randbelow(2**31 - 1) + 1


def emulate(results: Results, work: Path, wall: dict, level: int, started: float) -> int | None:
    seed = draw_seed()
    print(f"seed {seed} (TK_SEED=<n> replays one)")
    results.run_info(seed=seed)
    folder = work / "eval"
    folder.mkdir(parents=True)
    plan = bus.draw(level, seed)
    plan_path = folder / "plan.txt"
    plan_path.write_text(gen_plan.model_text(plan), encoding="ascii")
    (folder / "plan.json").write_text(bus.plan_text(plan), encoding="ascii")
    plan = bus.load_plan(folder / "plan.json")
    planned_s = plan["end"] / 1e6
    script = gen_resc.script(elf=work / "fw.elf", plan=plan_path, out=folder)
    assert script.endswith("quit\n")
    resc = folder / "run.resc"
    resc.write_text(script, encoding="ascii")
    budget, limit = run_limits(level, time.monotonic() - started)
    log = folder / "bus.log"
    if limit < budget:
        void(results, level, f"seed {seed}: the node was slow: {max(limit, 0):.0f} s of the evaluation's "
             f"{EVAL_LIMIT_S:.0f} s are left and a run is not started with less than {budget:.0f} s")
        return results.write(OUT)
    done = run_renode(resc, folder / "renode.log", timeout_s=limit, cpu_budget_s=budget, outputs=[log],
                      busy_limit=BUSY_LIMIT)
    print(f"renode seed {seed}: {done}")
    wall["renode"] = done["wall_seconds"]
    for file in ("bus.log", "plan.txt", "plan.json", "console.log", "renode.log"):
        if (folder / file).is_file():
            shutil.copyfile(folder / file, OUT / file)
    print(f"the bus log of this run: {OUT / 'bus.log'}")
    results.run_info(renode_cpu_seconds=done["cpu_seconds"], renode_cpu_budget=budget,
                     renode_busy_limit=BUSY_LIMIT, renode_busy=done.get("busy", {}),
                     renode_busy_last=done.get("busy_last", {}), renode_slice_cpu=done.get("slice_cpu", []),
                     renode_open_cpu=done.get("open_cpu"))
    results.log("firmware console", folder / "console.log", tail_lines=40)
    ending = completion.judge(done, [completion.TrustedLog("bus log", log, stamp=STAMP, reached=False)],
                              planned_s=planned_s)
    lines = run_judge.read_log(log) if log.is_file() else []
    load = run_judge.load(lines)
    # where the log stands: the last STAMP (the LOAD line follows it)
    last_line = next((x for x in reversed(lines) if x.split()[1:2] != ["LOAD"]), "")
    last = f" bus.log ends at the line '{last_line}'." if lines else ""
    if ending.cause == "firmware":
        record(results, "run-completes", False, f"seed {seed}: {ending.text}{last}", evidence=ending.evidence,
               at=[ending.reached_s or 0.0])
        busy_stop = done.get("busy_exceeded")
        if isinstance(busy_stop, dict):
            # A run stopped by the busy limit fails idle too, with the share the kit measured: it is
            # the reason. The checks after it were not flown, as for any other early end.
            share = round(float(busy_stop.get("share", 0.0)) * 100, 1)
            at = float(busy_stop.get("at", 0.0))
            detail = f"seed {seed}, busy {share:g} % of the first {at:.1f} s: {ending.text}"
            record(results, "idle", False, detail, evidence=[detail], at=[at])
        elif load:
            record_idle(results, seed, load, ending.reached_s or 0.0)
        return results.stop_after("emulated run", table.table(level), OUT)
    # A run stopped by its budget is void where labkit.completion blames the grading machine: processor
    # seconds grow with a node's load, by a factor of two at most, and the budget is three times the dearest
    # accepted design. A busy share above half at a mark or a run that turned dear for good (labkit 1.11.0) is
    # already the firmware's (ending.cause == "firmware" above); a load over the limit of `idle` in the
    # platform branch is the firmware's own on any host: it fails.
    if ending.cause == "platform" and done["cpu_exceeded"] and load and load[0] / load[1] > run_judge.LOAD_LIMIT:
        record_idle(results, seed, load, ending.reached_s or 0.0)
        code = results.stop_after("check idle", table.table(level), OUT)
        # run-completes is "not run", not failed: it only says where the run stood. labkit has no
        # call for a text of its own there (a check recorded as None would void the run).
        next(c for c in results._checks if c["id"] == "run-completes")["detail"] = (
            f"seed {seed}: the simulation was stopped at its processor budget at about "
            f"{ending.reached_s:.1f} s of {planned_s:g} s.{last}")
        return code
    renode_log = folder / "renode.log"
    # Renode exits 0 after a C# compile error: without the stations' finishing line nothing flew
    if ending.cause == "platform" or not lines or not renode_log.is_file() \
            or "BUS_PEER_FINISHED" not in renode_log.read_text(errors="replace"):
        text = ending.text if ending.cause else "the stations wrote no finishing line: nothing flew"
        void(results, level, f"seed {seed}: {text}", ending.evidence)
        return results.write(OUT)
    verdicts, measures, verdict = run_judge.judge(lines, plan)
    results.run_info(measures={name: [min(v), max(v), len(v)] for name, v in measures.items() if v})
    if verdict == "void":
        missing = run_judge.missing(lines, plan)
        what = f"the trusted events {', '.join(missing)} are not in bus.log" if missing else \
            "bus.log lacks END or stamps of the stations"
        void(results, level, f"seed {seed}: {what}")
        return results.write(OUT)
    if load is None:
        void(results, level, f"seed {seed}: the stations wrote no instruction counts in bus.log")
        return results.write(OUT)
    record(results, "run-completes", True, ending.text)
    record_idle(results, seed, load, planned_s)
    record_run(results, seed, verdicts, level)
    return None


def main() -> int:
    started = time.monotonic()
    level = level_of_image()
    results = Results(SCENARIO, f"{TITLE}, level {level}", variant=f"level-{level}")
    results.baseline(table.BASELINE[level])
    run_anyway = os.environ.get("TK_RUN_ANYWAY") == "1"
    results.run_info(level=level, matrix_only=(
        "TK_RUN_ANYWAY=1: a red host suite does not end this run" if run_anyway else ""))
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html", "bus.log"):
        (OUT / name).unlink(missing_ok=True)
    work = Path(tempfile.mkdtemp(prefix="turnkeeper-"))
    wall: dict = {}
    rows = table.table(level)

    def finish(code: int | None = None) -> int:
        wall["total"] = round(time.monotonic() - started, 1)
        results.run_info(wall_seconds=wall)
        print(f"wall seconds: {wall}")
        again = results.write(OUT)
        return again if code is None else code

    try:
        cases = suite.cases(random.Random(secrets.randbits(64)), level)
        trusted_paths = [p for p in (HARNESS_ROOT, SCRIPTS, KIT) if Path(p).exists()]
        manifest = Manifest.take(trusted_paths, quick=[p for p in QUICK if Path(p).exists()])
        app, refused = assemble(HARNESS_ROOT / "level" / "firmware", FIRMWARE, work)
        if refused:
            results.build(False)
            record(results, "build", False, refused)
            record_trusted(results, manifest)
            results.stop_after("build", rows, OUT)
            return finish()
        red = participant_steps(results, app, work, cases, run_anyway, wall, level)
        if red == "void":
            return finish()
        if not record_trusted(results, manifest):
            red = red or "comparison of the trusted files"
        if red:
            results.stop_after(red, rows, OUT)
            return finish()
        results.firmware(work / "fw.elf")
        # The seed is drawn now, when nothing that ran for the participant is alive.
        return finish(emulate(results, work, wall, level, started))
    except SandboxError as error:
        traceback.print_exc()
        void(results, level, f"the platform could not give a guarantee: SandboxError: {error}")
        return finish()
    except Exception as error:  # noqa: BLE001 - the grader's own instrument failed
        traceback.print_exc()
        void(results, level, f"the grader failed: {type(error).__name__}: {error}")
        return finish()


if __name__ == "__main__":
    raise SystemExit(main())
