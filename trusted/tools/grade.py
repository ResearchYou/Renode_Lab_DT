#!/usr/bin/env python3
"""One graded TimeCage evaluation of one level, in the order of labkit SANDBOX.md.  Exit 0 pass, 1 fail, 3 void.

    python3 -P /workspace/harness/trusted/tools/grade.py

The level is read from harness/level/LEVEL (written by the Dockerfile). Only src/sched.c and
src/sched_pure.c are taken from the participant; every other file of the application is the
harness's own copy.  They are built and the pure functions are run as the participant user
(labkit.sandbox, judged by labkit.hostjudge).  Every process of that user is dead and the trusted
files are compared before the seeds are drawn.  Then one run of 20 virtual s is emulated for each
of two seeds and judged by cage.evaluate() from the model's log and the plan alone.  A check
passes when it passes in every run.

Only the processor budget of a run, a constant of the level, lets a time limit fail the firmware.
A wall limit, a crash of the emulator, a build stopped at its limit or a missing END of the model
void the evaluation.

Environment, set outside the participant's files: TC_SEED=<n> flies that one seed.
TC_RUN_ANYWAY=1 flies the runs after a red host suite (mutant packs only; results.run_info
says so).
"""
from __future__ import annotations

import os
import random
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
sys.path[:0] = [str(HERE), str(TRUSTED / "native"), str(TRUSTED / "model"),
                os.environ.get("LABKIT_DIR", "/opt/labkit")]

import cage  # noqa: E402
import gen_plan  # noqa: E402
import gen_resc  # noqa: E402
import suite  # noqa: E402
import table  # noqa: E402
import validate  # noqa: E402
from labkit import Results, completion  # noqa: E402
from labkit.hostjudge import build_producer, judge, not_built  # noqa: E402
from labkit.resc import end_marker, run_renode  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox, SandboxError  # noqa: E402

WORKSPACE = Path("/workspace")
FIRMWARE = WORKSPACE / "firmware"
OUT = WORKSPACE / "output"
SCRIPTS = WORKSPACE / "scripts"
HARNESS_ROOT = TRUSTED.parent  # /workspace/harness in the image
QUICK = ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk", "/opt/zephyr-venv")
BOARD = "stm32f4_disco"
SCENARIO = "stm32f4-timecage"
TITLE = "TimeCage: a scheduler that contains overruns"
STUDENT_FILES = ("src/sched.c", "src/sched_pure.c")
MAX_FILE_BYTES = 1 << 20
RUNS_PER_EVALUATION = 2
STEP_ITERS = 1000
# Ten slices: the fifth pace mark (10.005 s) lies on half of the 20 s plan.
MARKS = 10
# The share of the virtual time the simulated processor may be busy, from the start to a mark.  The
# reference is busy up to 0.54 and 0.56 (tc13-measure).  Level 3 has no limit: the job that is stuck keeps
# the processor busy until it is cut, and a firmware that never cuts it is to be told by `stuck-cut`.
BUSY_LIMIT = {1: 0.9, 2: 0.9, 3: None}
# Not before the first full period of the longest task (the status job, at most 300 ms) has ended.
BUSY_AFTER_S = 0.3
# Processor seconds of one run: 3 times the reference's dearest (18.7, 15.7 and 29.3 s on tc12 and tc13),
# up to the next 10 s.  Level 3's 90 s does not fit two runs and the build in EVAL_LIMIT_S; 80 s does (2.7
# times).  Never cut by what an evaluation has already used.
CPU_BUDGET_S = {1: 60.0, 2: 50.0, 3: 80.0}
EVAL_LIMIT_S = 290.0        # of the 300 s: what is left after it is for judging and writing
MIN_RUN_WALL_S = 30.0       # with less left, a run is not started and the evaluation is void
BUILD_LIMIT_S = 120.0       # the reference builds in 17 s
CONSOLE_MARK = "TIMECAGE:"  # the lab's kernel says why it stopped the firmware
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
        shutil.copyfile(source, target)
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
                         f"-DUSER_CACHE_DIR={box.work}/home/zcache",
                         f"-DCAGE_STEP_ITERS={STEP_ITERS}"], limits=Limits(wall_s=BUILD_LIMIT_S))
        wall["build"] = round(build.seconds, 1)
        (OUT / "build.log").write_bytes(build.output)
        if build.timed_out:
            void(results, level, f"the build was stopped at its limit of {BUILD_LIMIT_S:.0f} s; a build "
                 "this slow is not your doing: you cannot change how it is built")
            return "void"
        results.build(build.ok, seconds=build.seconds, log_path=OUT / "build.log")
        ok = build.ok
        detail = "the 2 files built" if ok else next(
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
        made = build_producer(box, TRUSTED / "native" / "driver.c", ["app/src/sched_pure.c"],
                              include=["app/include"], given=[given / "include" / "sched.h"],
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


def console_line(folder: Path) -> str:
    """The first line of the firmware's console that the lab's kernel printed, or ""."""
    try:
        text = (folder / "console.log").read_bytes()[: 1 << 20].decode("utf-8", errors="replace")
    except OSError:
        return ""
    return next((line.strip()[:300] for line in text.splitlines() if line.startswith(CONSOLE_MARK)), "")


def quoted(text: str, console: str) -> str:
    return f"{text}; the firmware's console says: {console}" if console else text


def emulate_one(results: Results, seed: int, folder: Path, elf: Path, k: int, wall: dict,
                level: int, started: float, left: int):
    """One run.  ((verdicts, reasons, console line), None), or (None, the exit code of an
    evaluation that ends here)."""
    folder.mkdir(parents=True)
    plan_path = folder / "plan.txt"
    plan_path.write_text("\n".join(gen_plan.plan_lines(
        cage.draw(seed, level), iters=STEP_ITERS, end_us=cage.RUN_US, step_us=cage.STEP_US)) + "\n",
        encoding="ascii")
    script = gen_resc.script(elf=elf, plan=plan_path, out=folder, marks=MARKS)
    assert script.endswith("quit\n")
    resc = folder / "run.resc"
    resc.write_text(script[:-len("quit\n")] + "\n".join(end_marker(gen_resc.seconds_of(plan_path)))
                    + "\nquit\n", encoding="ascii")
    budget, limit = run_limits(level, time.monotonic() - started)
    log = folder / "oven.log"
    unflown = "; the other seed is not flown" if left else ""
    if limit < MIN_RUN_WALL_S:
        void(results, level, f"seed {seed}: the node was slow: {max(limit, 0):.0f} s of the evaluation's "
             f"{EVAL_LIMIT_S:.0f} s are left and a run is not started with less than {MIN_RUN_WALL_S:.0f} s; "
             f"evaluate again{unflown}")
        return None, results.write(OUT)
    done = run_renode(resc, folder / "renode.log", timeout_s=limit, cpu_budget_s=budget, outputs=[log],
                      busy_limit=BUSY_LIMIT[level], busy_after_s=BUSY_AFTER_S)
    name = f"run{k}"
    print(f"renode {name} seed {seed}: {done}")
    wall[name] = done["wall_seconds"]
    out = OUT / name
    out.mkdir(parents=True, exist_ok=True)
    for file in ("oven.log", "plan.txt", "console.log", "renode.log", "stats.txt"):
        if (folder / file).is_file():
            shutil.copyfile(folder / file, out / file)
    if k == 1 and log.is_file():
        shutil.copyfile(log, OUT / "oven.log")          # the scenario's evidence file
    results.run_info(**{f"renode_cpu_seconds_{name}": done["cpu_seconds"],
                        f"renode_cpu_budget_{name}": budget,
                        f"renode_busy_{name}": done.get("busy", {}),
                        f"renode_busy_last_{name}": done.get("busy_last", {})})
    results.log(f"{name} firmware console", folder / "console.log", tail_lines=40)
    console = console_line(folder)
    ending = completion.judge(done, [completion.TrustedLog(f"seed {seed} oven log", log, end=r"\d+ END",
                                                           reached=False)])
    if ending.cause == "firmware":
        record(results, "run-completes", False, quoted(f"seed {seed}: {ending.text}{unflown}", console),
               evidence=ending.evidence, at=[ending.reached_s or 0.0])
        return None, results.stop_after("emulated run", table.table(level), OUT)
    head = ""
    if log.is_file():
        with log.open("rb") as handle:
            head = handle.readline(100).decode("ascii", errors="replace")
    if ending.cause == "platform" or " MODEL " not in head:
        text = ending.text if ending.cause else "the bench's log does not start with its first line"
        void(results, level, f"seed {seed}: {text}{unflown}", ending.evidence)
        return None, results.write(OUT)
    reasons: dict = {}
    try:
        lines = log.read_text(encoding="ascii").splitlines()
        verdicts, measures = cage.evaluate(lines, validate.read_plan(plan_path), reasons)
    except (ValueError, IndexError, KeyError) as error:
        void(results, level, f"seed {seed}: the bench's log cannot be read: {type(error).__name__}: {error}")
        return None, results.write(OUT)
    results.run_info(**{f"measures_{name}": measures})
    return (verdicts, reasons, console), None


def record_runs(results: Results, runs: list, level: int) -> None:
    """Judge every run; a check fails when it fails in any run.  The first failed check quotes
    the lab's kernel line of the firmware's console."""
    failed = {c for _, (verdicts, _, _) in runs for c, v in verdicts.items() if v == "fail"}
    voided = {c for _, (verdicts, _, _) in runs for c, v in verdicts.items() if v == "void"}
    if voided and not failed:
        void(results, level, f"the bench's log lacks a trusted event ({', '.join(sorted(voided))})")
        return
    console = next((c for _, (_, _, c) in runs if c), "")
    for check in table.run_checks(level):
        if check in failed:
            per_seed = [[f"seed {seed}, {t}" for t in reasons.get(check, [])]
                        for seed, (_, reasons, _) in runs]
            texts = [t for part in per_seed for t in part[:6]] or ["failed with no recorded reason"]
            first = "; ".join(part[0] for part in per_seed if part) or texts[0]
            at = [float(texts[0].rsplit("(at ", 1)[1][:-3])] if texts[0].endswith(" s)") else [20.0]
            record(results, check, False, quoted(first, console), evidence=texts[:12], at=at)
            console = ""
        elif check in voided:
            record(results, check, None, "not judged: a trusted event is missing")
        else:
            record(results, check, True, "passed with " + " and ".join(f"seed {seed}" for seed, _ in runs))


def seeds() -> list[int]:
    if os.environ.get("TC_SEED"):
        return [int(os.environ["TC_SEED"])]
    drawn: set[int] = set()
    while len(drawn) < RUNS_PER_EVALUATION:
        drawn.add(secrets.randbelow(2**31 - 1) + 1)
    return sorted(drawn)


def emulate(results: Results, work: Path, wall: dict, level: int, started: float) -> int | None:
    drawn = seeds()
    print(f"seeds {drawn} (TC_SEED=<n> replays one)")
    results.run_info(seeds=drawn)
    runs = []
    for k, seed in enumerate(drawn, 1):
        outcome, code = emulate_one(results, seed, work / "eval" / f"run{k}", work / "fw.elf", k, wall,
                                    level, started, len(drawn) - k)
        if code is not None:
            return code
        runs.append((seed, outcome))
    record_runs(results, runs, level)
    return None


def main() -> int:
    started = time.monotonic()
    level = level_of_image()
    results = Results(SCENARIO, f"{TITLE}, level {level}", variant=f"level-{level}")
    results.baseline(table.BASELINE[level])
    run_anyway = os.environ.get("TC_RUN_ANYWAY") == "1"
    results.run_info(level=level, matrix_only=(
        "TC_RUN_ANYWAY=1: a red host suite does not end this run" if run_anyway else ""))
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html", "oven.log"):
        (OUT / name).unlink(missing_ok=True)
    work = Path(tempfile.mkdtemp(prefix="timecage-"))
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
        trusted_paths = [p for p in (HARNESS_ROOT, SCRIPTS, "/opt/labkit") if Path(p).exists()]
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
        # The seeds are drawn now, when nothing that ran for the participant is alive.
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
