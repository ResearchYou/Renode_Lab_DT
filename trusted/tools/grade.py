#!/usr/bin/env python3
"""One graded StackWatch evaluation of one level.  Exit 0 pass, 1 fail, 3 void.

    python3 -P /workspace/harness/trusted/tools/grade.py

The level is read from harness/level/LEVEL (written by the Dockerfile). Only the participant's
two files are taken (STUDENT_FILES); every other file of the application is the harness's own
copy. They are built and the pure functions are run as the participant user (labkit.sandbox,
judged by labkit.hostjudge).  Every process of that user is dead and the trusted files are
compared before the seed is drawn.  Then one run of the drawn plan is emulated and judged by
watch.evaluate() from bench.log, the store dumps and the plan alone.

Only the processor budget of a run, a constant of the level, lets a time limit fail the firmware
(and only when the run had come less than half of its plan: labkit.completion).  A wall limit, a
crash of the emulator, a build stopped at its limit or a missing trusted event void the
evaluation.

Environment, set outside the participant's files: SW_SEED=<n> flies that seed.
SW_RUN_ANYWAY=1 flies the run after a red host suite (mutant rows only; results.run_info says so).
"""
from __future__ import annotations

import os
import random
import re
import subprocess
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

import gen_plan  # noqa: E402
import gen_resc  # noqa: E402
import suite  # noqa: E402
import table  # noqa: E402
import watch  # noqa: E402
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
SCENARIO = "stm32f4-stackwatch"
TITLE = "StackWatch: a crash recorder that survives the reset"
STUDENT_FILES = ("src/watch_pure.c", "src/watch.c")
MAX_FILE_BYTES = 1 << 20
# Processor seconds of the run: at least 3 times the reference's most on the image, rounded up to
# 10 s (docs/MEASUREMENTS.md). Never cut by what the evaluation has already used.
CPU_BUDGET_S = {1: 20.0, 2: 20.0}
EVAL_LIMIT_S = 290.0        # of the 300 s: what is left after it is for judging and writing
BUILD_LIMIT_S = 150.0
STAMP = r"(\d+) STAMP"
# the harness's symbols whose addresses the bench is told: a second definition would move them
HARNESS_SYMBOLS = tuple(gen_resc.RANGES.values()) + tuple(f"sw_udf{i}" for i in range(8))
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


def build_command(level: int, work: str) -> list[str]:
    hooks = [] if level >= 2 else ["-DSW_JOB_HOOKS=0"]
    return ["west", "build", "-p", "always", "-b", BOARD, "-d", "build", "app", "--",
            f"-DUSER_CACHE_DIR={work}/home/zcache", *hooks]


def doubled_names(nm_text: str) -> list[str]:
    """Harness symbols that `nm` shows twice: a student's definition under the harness's name."""
    names = [row.split()[-1] for row in nm_text.splitlines() if row.split()]
    return [name for name in HARNESS_SYMBOLS if names.count(name) > 1]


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
        build = box.run(build_command(level, box.work), limits=Limits(wall_s=BUILD_LIMIT_S))
        wall["build"] = round(build.seconds, 1)
        (OUT / "build.log").write_bytes(build.output)
        if build.timed_out:
            void(results, level, f"the build was stopped at its limit of {BUILD_LIMIT_S:.0f} s; a build "
                 "this slow is not your doing: you cannot change how it is built")
            return "void"
        ok = build.ok
        detail = "your files built" if ok else next(
            (row.strip() for row in build.text.splitlines()
             if "error:" in row or "undefined reference" in row), build.why())
        if ok:
            try:
                box.fetch("build/zephyr/zephyr.elf", work / "fw.elf", magic=b"\x7fELF")
            except FetchError as error:
                ok, detail = False, f"the build left no usable ELF: {error}"
        if ok:
            twice = doubled_names(subprocess.run([gen_resc.nm_path(), str(work / "fw.elf")], check=True,
                                                 capture_output=True, text=True).stdout)
            if twice:
                ok, detail = False, f"your files define a name of the harness: {', '.join(twice)}"
        results.build(ok, seconds=build.seconds, log_path=OUT / "build.log")
        record(results, "build", ok, detail)
        if not ok:
            return "build"
        started = time.monotonic()
        made = build_producer(box, TRUSTED / "native" / "driver.c", ["app/src/watch_pure.c"],
                              include=["app/include", "app/tests/host"],
                              given=[given / "include" / "watch.h"],
                              cflags=("-std=gnu11", "-O1", "-Wall"))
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


def time_of(text: str) -> float:
    """The virtual second a reason names ("bench.log <t> us")."""
    found = re.search(r"bench\.log (\d+)", text)
    return int(found[1]) / 1e6 if found else 0.0


def record_run(results: Results, seed: int, verdicts, level: int) -> None:
    reasons = getattr(verdicts, "reasons", {})
    for check in table.run_checks(level):
        if check == "run-completes":
            continue
        text = verdicts[check]
        if text == "pass":
            record(results, check, True, f"passed with seed {seed}")
            continue
        texts = reasons.get(check) or [text.removeprefix("fail: ")]
        record(results, check, False, f"seed {seed}, {texts[0]}",
               evidence=[f"seed {seed}, {t}" for t in texts[:12]], at=[time_of(texts[0])])


def draw_seed() -> int:
    if os.environ.get("SW_SEED"):
        return int(os.environ["SW_SEED"])
    return secrets.randbelow(2**31 - 1) + 1


def emulate(results: Results, work: Path, wall: dict, level: int, started: float) -> int | None:
    seed = draw_seed()
    print(f"seed {seed} (SW_SEED=<n> replays one)")
    results.run_info(seed=seed)
    folder = work / "eval"
    folder.mkdir(parents=True)
    plan_path = folder / "plan.txt"
    plan_path.write_text(gen_plan.text_of(gen_plan.plan_of(seed, level)), encoding="ascii")
    elf = work / "fw.elf"
    script = gen_resc.script(elf=elf, plan=plan_path, out=folder, syms=gen_resc.symbols(elf))
    assert script.endswith("quit\n")
    planned = gen_resc.seconds_of(plan_path)
    resc = folder / "run.resc"
    resc.write_text(script[:-len("quit\n")] + "\n".join(end_marker(planned)) + "\nquit\n", encoding="ascii")
    budget, limit = run_limits(level, time.monotonic() - started)
    log = folder / "bench.log"
    if limit < budget + 1:
        void(results, level, f"seed {seed}: the node was slow: {max(limit, 0):.0f} s of the evaluation's "
             f"{EVAL_LIMIT_S:.0f} s are left and a run is not started with less than its budget of "
             f"{budget:.0f} s")
        return None
    done = run_renode(resc, folder / "renode.log", timeout_s=limit, cpu_budget_s=budget, outputs=[log])
    print(f"renode seed {seed}: {done}")
    wall["renode"] = done["wall_seconds"]
    for file in ("bench.log", "store.txt", "plan.txt", "console.log", "renode.log"):
        if (folder / file).is_file():
            shutil.copyfile(folder / file, OUT / file)
    print(f"the bench's log of this run: {OUT / 'bench.log'}")
    results.run_info(renode_cpu_seconds=done["cpu_seconds"], renode_cpu_budget=budget)
    results.log("firmware console", folder / "console.log", tail_lines=40)
    ending = completion.judge(done, [completion.TrustedLog("bench log", log, stamp=STAMP, reached=False)],
                              planned_s=planned)
    if ending.cause == "firmware":
        last = log.read_text(encoding="ascii", errors="replace").splitlines()[-1:] if log.is_file() else []
        quoted = f" bench.log ends at the line '{last[0]}'." if last else ""
        record(results, "run-completes", False, f"seed {seed}: {ending.text}{quoted}",
               evidence=[*ending.evidence, *(f"bench.log: {line}" for line in last)],
               at=[ending.reached_s or 0.0])
        results.stop_after("emulated run", table.table(level), OUT)
        return None
    head = ""
    if log.is_file():
        with log.open("rb") as handle:
            head = handle.readline(100).decode("ascii", errors="replace")
    # Renode exits 0 after a C# compile error: without the bench's first line nothing flew
    if ending.cause == "platform" or " MODEL " not in head:
        text = ending.text if ending.cause else "bench.log does not start with its MODEL line"
        void(results, level, f"seed {seed}: {text}", ending.evidence)
        return None
    text = log.read_text(encoding="ascii", errors="replace")
    try:
        if not text.endswith("\n"):
            raise ValueError("bench.log ends inside a line")
        verdicts = watch.evaluate(text.splitlines(), watch.dump_parse((folder / "store.txt").read_text()),
                                  gen_plan.plan_from_text(plan_path.read_text(encoding="ascii")))
    except (ValueError, KeyError, IndexError, OSError) as error:
        verdicts = {"void": f"unreadable run: {type(error).__name__}: {error}"}
    if "void" in verdicts:
        void(results, level, f"seed {seed}: {verdicts['void']}", ending.evidence)
        return None
    record(results, "run-completes", True, ending.text)
    record_run(results, seed, verdicts, level)
    return None


def main() -> int:
    started = time.monotonic()
    level = level_of_image()
    results = Results(SCENARIO, f"{TITLE}, level {level}", variant=f"level-{level}")
    results.baseline(table.BASELINE[level])
    run_anyway = os.environ.get("SW_RUN_ANYWAY") == "1"
    results.run_info(level=level, matrix_only=(
        "SW_RUN_ANYWAY=1: a red host suite does not end this run" if run_anyway else ""))
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html", "bench.log", "store.txt"):
        (OUT / name).unlink(missing_ok=True)
    work = Path(tempfile.mkdtemp(prefix="stackwatch-"))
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
        # The seed is drawn now, when nothing that ran for the participant is alive.
        emulate(results, work, wall, level, started)
        return finish()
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
