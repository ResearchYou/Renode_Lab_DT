#!/usr/bin/env python3
"""One graded QuietTick evaluation of one level, in the order of labkit SANDBOX.md.  Exit 0 pass, 1 fail, 3 void.

    python3 -P /workspace/harness/trusted/tools/grade.py

The level is read from harness/level/LEVEL (written by the Dockerfile). Only the participant's
files are taken (STUDENT_FILES); every other file of the application is the harness's own copy.
They are built and the pure functions are run as the participant user (labkit.sandbox, judged by
labkit.hostjudge).  Every process of that user is dead and the trusted files are compared before
the seed is drawn.  Then one run of 30 virtual s is emulated and judged by meter.evaluate() from
the peer's log and the plan alone.

Only the processor budget of a run, a constant of the level, lets a time limit fail the firmware
(and only when the run had come less than half of its 30 s: labkit.completion).  The bench itself
halts a firmware that runs more than 2 000 000 instructions in 100 ms, which fails idle-cost; the
kit's busy-share limit is not set here because that halt comes before the first pace mark.  A wall
limit, a crash of the emulator, a build stopped at its limit or a missing trusted event void the
evaluation.

Environment, set outside the participant's files: QT_SEED=<n> flies that seed.
QT_RUN_ANYWAY=1 flies the run after a red host suite (mutant rows only; results.run_info says so).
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
SCENARIO = "stm32f4-quiettick"
TITLE = "QuietTick: a meter logger that sleeps"
STUDENT_FILES = {1: ("src/meter_pure.c", "src/app.c"), 2: ("src/meter_pure.c", "src/app.c", "app.conf")}
MAX_FILE_BYTES = 1 << 20
# Processor seconds of the run: at least 3 times the reference's most on the image, rounded up to
# 10 s (docs/MEASUREMENTS.md). On qt07b the margin runs used up to 13.531 s at level 1 and 11.265 s
# at level 2 under host load, so both levels are 50 s (3.7 and 4.4 times those mosts). Never cut
# by what the evaluation has already used.
CPU_BUDGET_S = {1: 50.0, 2: 50.0}
# No busy limit of the kit's: MeterPeer.cs halts a processor that runs more than 2 000 000 instructions in 100 ms
# (a share of 20 %) at the first sample, long before the first pace mark at 3 s. The shares are only recorded.
PLANNED_S = 30.0
EVAL_LIMIT_S = 290.0        # of the 300 s: what is left after it is for judging and writing
MIN_RUN_WALL_S = 30.0       # with less left, the run is not started and the evaluation is void
BUILD_LIMIT_S = 150.0
CONF_LINE = re.compile(rb"CONFIG_TICKLESS_KERNEL=[yn]")
CONF_UNSET = re.compile(rb"#\s*CONFIG_\w+ is not set")  # Kconfig reads this comment as "=n"
STAMP = r"(\d+) SAMPLE instr="
AGAIN = "The evaluation was not judged and may be run again."


def level_of_image() -> int:
    return int((HARNESS_ROOT / "level" / "LEVEL").read_text(encoding="ascii"))


def run_limits(level: int, elapsed_s: float) -> tuple[float, float]:
    """(processor budget, wall limit) of a run that starts elapsed_s into the evaluation."""
    return CPU_BUDGET_S[level], EVAL_LIMIT_S - elapsed_s


def clean_conf(data: bytes) -> tuple[bytes, str]:
    """The participant's app.conf reduced to its option lines, or why it is refused."""
    kept = []
    for n, line in enumerate(data.splitlines(), 1):
        text = line.strip()
        if CONF_LINE.fullmatch(text):
            kept.append(text + b"\n")
        elif text and (not text.startswith(b"#") or CONF_UNSET.match(text)):
            return b"", (f"app.conf line {n} is not taken: {text[:80].decode('ascii', 'replace')!r}; only blank "
                         "lines, comments and CONFIG_TICKLESS_KERNEL=y or =n are")
    return b"".join(kept), ""


def assemble(given_tree: Path, firmware: Path, work: Path, level: int) -> tuple[Path, str]:
    """The harness's application with the participant's files.

    Returns the tree and "" or why a file was not taken.  No link is followed: root reads these
    files, and a link could name one the participant cannot read.
    """
    app = work / "app"
    shutil.copytree(given_tree, app, symlinks=True)
    for name in STUDENT_FILES[level]:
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
        data = source.read_bytes()
        if name == "app.conf":
            data, why = clean_conf(data)
            if why:
                return app, why
        target.write_bytes(data)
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
        made = build_producer(box, TRUSTED / "native" / "driver.c", ["app/src/meter_pure.c"],
                              include=["app/include"], given=[given / "include" / "meter.h"],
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


def time_of(text: str) -> float:
    """The virtual second a reason names ("peer.log <t> us")."""
    found = re.search(r"peer\.log (\d+)", text)
    return int(found[1]) / 1e6 if found else 0.0


def record_run(results: Results, seed: int, verdicts: dict, reasons: dict, level: int) -> None:
    voided = [c for c, (v, _) in verdicts.items() if v == "void"]
    if voided:
        void(results, level, f"seed {seed}: {verdicts[voided[0]][1]}")
        return
    for check in table.run_checks(level):
        if check == "run-completes":
            continue
        result, reason = verdicts[check]
        if result == "fail":
            texts = reasons.get(check) or [reason]
            record(results, check, False, f"seed {seed}, {texts[0]}",
                   evidence=[f"seed {seed}, {t}" for t in texts[:12]], at=[time_of(texts[0])])
        else:
            record(results, check, True, f"passed with seed {seed}")


def draw_seed() -> int:
    if os.environ.get("QT_SEED"):
        return int(os.environ["QT_SEED"])
    return secrets.randbelow(2**31 - 1) + 1


def emulate(results: Results, work: Path, wall: dict, level: int, started: float) -> int | None:
    seed = draw_seed()
    print(f"seed {seed} (QT_SEED=<n> replays one)")
    results.run_info(seed=seed)
    folder = work / "eval"
    folder.mkdir(parents=True)
    plan_path = folder / "plan.txt"
    plan_path.write_text(gen_plan.drawn(seed, level), encoding="ascii")
    script = gen_resc.script(elf=work / "fw.elf", plan=plan_path, out=folder)
    assert script.endswith("quit\n")
    resc = folder / "run.resc"
    resc.write_text(script, encoding="ascii")
    budget, limit = run_limits(level, time.monotonic() - started)
    log = folder / "peer.log"
    if limit < MIN_RUN_WALL_S:
        void(results, level, f"seed {seed}: the node was slow: {max(limit, 0):.0f} s of the evaluation's "
             f"{EVAL_LIMIT_S:.0f} s are left and a run is not started with less than {MIN_RUN_WALL_S:.0f} s")
        return results.write(OUT)
    done = run_renode(resc, folder / "renode.log", timeout_s=limit, cpu_budget_s=budget, outputs=[log])
    print(f"renode seed {seed}: {done}")
    wall["renode"] = done["wall_seconds"]
    for file in ("peer.log", "plan.txt", "console.log", "renode.log"):
        if (folder / file).is_file():
            shutil.copyfile(folder / file, OUT / file)
    print(f"the peer's log of this run: {OUT / 'peer.log'}")
    results.run_info(renode_cpu_seconds=done["cpu_seconds"], renode_cpu_budget=budget,
                     renode_busy=done.get("busy", {}), renode_reached_seconds=done.get("reached_seconds"))
    results.log("firmware console", folder / "console.log", tail_lines=40)
    ending = completion.judge(done, [completion.TrustedLog("meter peer log", log, stamp=STAMP, reached=False)],
                              planned_s=PLANNED_S)
    if ending.cause == "firmware":
        record(results, "run-completes", False, f"seed {seed}: {ending.text}", evidence=ending.evidence,
               at=[ending.reached_s or 0.0])
        return results.stop_after("emulated run", table.table(level), OUT)
    head = ""
    if log.is_file():
        with log.open("rb") as handle:
            head = handle.readline(100).decode("ascii", errors="replace")
    # Renode exits 0 after a C# compile error: without the model's first line nothing flew
    if ending.cause == "platform" or " MODEL " not in head:
        text = ending.text if ending.cause else "the peer's log does not start with its MODEL line"
        void(results, level, f"seed {seed}: {text}", ending.evidence)
        return results.write(OUT)
    plan = run_judge.plan_from_text(plan_path.read_text(encoding="ascii"))
    reasons: dict = {}
    verdicts, measures = run_judge.judge(log.read_text(encoding="ascii", errors="replace").splitlines(), plan, reasons)
    results.run_info(measures=measures)
    record(results, "run-completes", True, ending.text)
    record_run(results, seed, verdicts, reasons, level)
    return None


def main() -> int:
    started = time.monotonic()
    level = level_of_image()
    results = Results(SCENARIO, f"{TITLE}, level {level}", variant=f"level-{level}")
    results.baseline(table.BASELINE[level])
    run_anyway = os.environ.get("QT_RUN_ANYWAY") == "1"
    results.run_info(level=level, matrix_only=(
        "QT_RUN_ANYWAY=1: a red host suite does not end this run" if run_anyway else ""))
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html", "peer.log"):
        (OUT / name).unlink(missing_ok=True)
    work = Path(tempfile.mkdtemp(prefix="quiettick-"))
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
        app, refused = assemble(HARNESS_ROOT / "level" / "firmware", FIRMWARE, work, level)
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
