#!/usr/bin/env python3
"""One graded run, in the order of labkit's SANDBOX.md. Exit code 0 pass, 1 fail, 3 void.

    python3 -P /workspace/harness/tools/grade.py

Build and host suite run as another user; then every process of that user is dead and the grader's
files are compared; then the seed is drawn; then Renode runs. The verdict comes from the two files the codec
wrote outside the emulated machine: dac.s16 (what it played) and events.log.

Environment, set by the staff and never by the participant's files: GV_SEED replays a draw;
GV_RUN_ANYWAY=1 runs the emulation after a red host suite (mutant matrix only; the results say so); GV_ADVANCE=0 holds Renode to
real time, as it is by default.
"""

from __future__ import annotations

import os
import random
import secrets
import shutil
import sys
import traceback
import wave
from pathlib import Path

HARNESS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HARNESS / part) for part in ("tools", "model", "native")] + [os.environ.get("LABKIT_DIR", "/opt/labkit")]

import checks  # noqa: E402
import gen_resc  # noqa: E402
import suite  # noqa: E402
from gv_plan import BURST, FS, Plan, load, save  # noqa: E402
from labkit import Results, completion  # noqa: E402
from labkit.hostjudge import build_producer, judge, not_built  # noqa: E402
from labkit.resc import RENODE_ARGS, run_renode  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox  # noqa: E402

FIRMWARE = Path("/workspace/firmware")
SEED_TREE = Path("/workspace/firmware_seed")
OUT = Path("/workspace/output")
WORK = Path("/tmp/garavoce")
QUICK = ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk", "/opt/zephyr-venv")
BOARD = "stm32f4_disco"
# Processor seconds of Renode; docs/MEASUREMENTS.md has what the reference and the polling designs need.
# 280 s is three times the dearest accepted design (poll_yield, 90.104 s at level 2, gv07-meas-l2) rounded
# up to the next 10 s; the wall limit stays above it.
CPU_BUDGET_S, WALL_LIMIT_S = 280.0, 500.0
LEVEL = 1       # read_level() sets it

HINTS = {
    "stream-order": "Which half does the interrupt report, and which one do you read and write?",
    "block-deadline": "The report has the time of every codec_done. What is still running when the next interrupt comes?",
    "filter-accuracy": "Which sample of the block is the first wrong one: one of the first 62, or any? tests/run.sh is the fast way to see.",
    "whine-rejection": "Without the filter the whine stays; without the speech there is nothing to announce.",
    "loud-passage": "What does your code do with a result of 38000, and where?",
    "hum-rejection": "Is every notch there? How far does a coefficient move when you round it?",
    "idle-noise": "What does your filter feed back when the input is zero, and with how many bits?",
    "gain-ramp": "Where does the ramp start, where does it end, and which block does the new gain belong to?",
    "clock-loss": "What is still in tx when the codec comes back, and who wrote it last?",
}


class PlatformError(RuntimeError):
    """The grader's side failed; nothing is said about the firmware."""


def read_level() -> int:
    level = int((HARNESS / "level/LEVEL").read_text(encoding="ascii"))
    if level not in (1, 2):
        raise PlatformError(f"level {level}")
    return level


def given(level: int) -> list[Path]:
    """The folders of given files, the later ones over the earlier ones."""
    return [HARNESS / "given", *([HARNESS / "given_l2"] if level == 2 else [])]


def assemble(work: Path) -> Path:
    """The participant's src/ with the given files back in place. Nothing else of their tree is built: a Kconfig, a
    board file or a CMakeLists.txt could switch the floating-point unit on or run commands."""
    source = FIRMWARE if (FIRMWARE / "src").is_dir() else SEED_TREE
    app = work / "app"
    app.mkdir()
    shutil.copytree(source / "src", app / "src", symlinks=True)
    for base in given(LEVEL):
        for path in sorted(base.rglob("*")):
            target = app / path.relative_to(base)
            if path.is_dir():
                target.mkdir(exist_ok=True)
            else:
                if target.is_symlink() or target.is_file():
                    target.unlink()
                shutil.copyfile(path, target)
    return app


def participant_steps(results: Results, app: Path, cases: list, run_anyway: bool) -> str:
    """Everything that executes participant code outside Renode. Returns the stage that was red, or ''."""
    # engine.c needs Zephyr: only the emulated run judges it.
    others = {p.name for p in (HARNESS / "given/src").glob("*.c")} | {"engine.c"}
    mine = sorted(f"app/src/{p.name}" for p in (app / "src").glob("*.c") if p.name not in others)
    with Sandbox(hide=[HARNESS, WORK], protect=[HARNESS.parent / "scripts", OUT]) as box:
        box.put(app, "app")
        build = box.run(["west", "build", "-p", "always", "-b", BOARD, "-d", "build", "app", "--",
                         f"-DUSER_CACHE_DIR={box.work}/home/zcache"], limits=Limits(wall_s=600.0))
        (OUT / "build.log").write_bytes(build.output)
        results.build(build.ok, seconds=build.seconds, log_path=OUT / "build.log")
        ok = build.ok
        text = "the firmware built" if ok else next(
            (row.strip() for row in build.text.splitlines() if "error:" in row or "undefined reference" in row), build.why())
        if ok:
            try:
                box.fetch("build/zephyr/zephyr.elf", WORK / "cabinet.elf", magic=b"\x7fELF")
            except FetchError as error:
                ok, text = False, f"the build left no usable ELF: {error}"
        results.check("build", checks.TABLE["build"][2], ok, group="build", detail=text)
        if not ok:
            return "build"
        made = build_producer(box, HARNESS / "native/driver.c", [*mine, "app/src/coeffs.c"],
                              include=["app/include", "app/src"], cflags=("-std=gnu11", "-O1", "-Wall", f"-DGARA_LEVEL={LEVEL}"))
        verdict = suite.explain(cases, judge(box, cases), LEVEL) if made.ok else not_built(cases, made)
        good = verdict.check(results, "native-tests", checks.TABLE["native-tests"][2], see="Section 6",
                             hint="Each line names a call and what your function returned; tests/run.sh is the fast way to try.")
        (OUT / "host_tests.log").write_text("".join(
            f"{'PASS' if r.ok else 'FAIL'} {r.id}{': ' + r.detail if r.detail else ''}\n" for r in verdict.results), encoding="utf-8")
    return "" if good or run_anyway else "host suite"


def evidence(plan: Plan) -> tuple[list[int], list[str]]:
    """What the codec wrote, after a look at the instrument itself. PlatformError makes the run void."""
    events = (WORK / "events.log").read_text(encoding="ascii").splitlines()
    dac = load(WORK / "dac.s16")
    if events[0] != f"BOOT bursts={plan.bursts}" or events[-1] != f"END {plan.bursts}":
        raise PlatformError(f"events.log goes from {events[0]!r} to {events[-1]!r}, not over {plan.bursts} bursts")
    if len(dac) != plan.samples + BURST:
        raise PlatformError(f"dac.s16 has {len(dac)} samples, {plan.samples + BURST} belong to this run")
    if load(WORK / "capture.s16") != plan.capture:
        raise PlatformError("capture.s16 is not the recording that was drawn")
    checks.self_test(suite.H)
    return dac, events


def describe(results: Results, run: checks.Run) -> None:
    """Windows and plots of the report: the levels, 0.1 s a point, on the time axis of the output."""
    ids = {"announcement": ["stream-order", "filter-accuracy", "whine-rejection", "hum-rejection"], "silence": ["idle-noise"],
           "loud": ["loud-passage"], "losses": ["filter-accuracy", "clock-loss"]}
    late = checks.DELAY / FS
    for p in run.plan.passages:
        results.window(p.name, p.start / FS + late, p.end / FS + late, checks=ids[p.kind])

    def levels(values: list[float]) -> list[tuple[float, float]]:
        step = FS // 10
        return [(i / FS + late, max(-110.0, checks.rms_db(values[i:i + step]))) for i in range(0, len(values) - step + 1, step)]

    results.series("output-level", "Level of your output", levels(run.played), x_label="time (s)", y_label="dBFS")
    results.series("error-level", "Level of the error: your output minus the exact one", levels([a - b for a, b in zip(run.played, run.ideal)]),
                   x_label="time (s)", y_label="dBFS", bands=[{"y": checks.ERROR_LIMIT_DB, "name": "limit"}])


def emulate(results: Results, seed: int) -> int | None:
    """Renode, its ending and the checks. An exit code when the run ends early."""
    plan = Plan(seed, LEVEL)
    save(plan.capture, WORK / "capture.s16")
    script = gen_resc.write_run(WORK / "cabinet.elf", HARNESS / "model/GaraCodec.cs", WORK, plan,
                                advance_immediately=os.environ.get("GV_ADVANCE") != "0")
    run = run_renode(script, WORK / "renode.log", timeout_s=WALL_LIMIT_S, cpu_budget_s=CPU_BUDGET_S,
                     args=(*RENODE_ARGS, "--plain"), hold_stdin=True)
    for name in ("capture.s16", "dac.s16", "events.log", "uart.log", "renode.log"):
        if (WORK / name).is_file():
            shutil.copyfile(WORK / name, OUT / name)
    for name in ("capture", "dac"):     # to listen to
        if (WORK / f"{name}.s16").is_file():
            with wave.open(str(OUT / f"{name}.wav"), "wb") as sound:
                sound.setparams((1, 2, FS, 0, "NONE", ""))
                sound.writeframes((WORK / f"{name}.s16").read_bytes())
    results.log("what your firmware printed", OUT / "uart.log")
    results.log("Renode", OUT / "renode.log", tail_lines=60)
    results.run_info(seed=seed, level=LEVEL, virtual_seconds=plan.samples / FS, renode_exit=run["exit_code"],
                     renode_wall_seconds=run["wall_seconds"], renode_cpu_seconds=run["cpu_seconds"],
                     renode_busy=run.get("busy"), renode_busy_last=run.get("busy_last"))
    print(f"renode: {run}")
    # The codec has a clock of its own and logs END whatever the firmware does.
    log = completion.TrustedLog("codec", WORK / "events.log", boot=r"BOOT ", end=r"END \d+$")
    ended = completion.judge(run, [log]).stop(results, checks.table(LEVEL), OUT)
    if ended is not None:
        return ended
    dac, events = evidence(plan)
    judged = checks.Run(plan, dac, events, suite.H)
    describe(results, judged)
    for found in checks.judge_run(judged):
        group, weight, title = checks.checks_of(LEVEL)[found.id]
        results.check(found.id, title, found.ok, group=group, weight=weight, detail=found.detail,
                      expected="" if found.ok else found.expected, actual="" if found.ok else found.actual, at=found.at,
                      hint="" if found.ok else HINTS[found.id], see="" if found.ok else "Section 6")
        for m in found.margins:
            results.metric(f"{found.id}.{m.quantity}", round(m.worst, 4), unit=m.unit, group=group, target=f"< {m.limit:.4g}")
    return None


def main() -> int:
    global LEVEL
    LEVEL = read_level()
    results = Results("garavoce", "GaraVoce: the announcement filter of a railway station", variant=f"level-{LEVEL}")
    results.baseline(checks.BASELINE)
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html", "dac.s16", "events.log", "capture.s16", "dac.wav", "capture.wav"):
        (OUT / name).unlink(missing_ok=True)
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(mode=0o700)
    table, run_anyway = checks.table(LEVEL), os.environ.get("GV_RUN_ANYWAY") == "1"
    if run_anyway:
        results.run_info(matrix_only="GV_RUN_ANYWAY=1: a red host suite does not end this run")
        print("GV_RUN_ANYWAY=1 (matrix only): a red host suite does not end this run")
    try:
        cases = suite.cases(random.SystemRandom(), LEVEL)
        app = assemble(WORK)
        trusted = Manifest.take([HARNESS, HARNESS.parent / "scripts", *[p for p in ["/opt/labkit"] if Path(p).exists()]],
                                quick=[p for p in QUICK if Path(p).exists()])
        red = participant_steps(results, app, cases, run_anyway)
        if not trusted.check(results):
            red = red or "comparison of the trusted files"
        if red:
            return results.stop_after(red, table, OUT)
        results.firmware(WORK / "cabinet.elf")
        # Drawn now, when nothing that ran for the participant is alive.
        seed = int(os.environ.get("GV_SEED") or secrets.randbelow(2**31 - 1) + 1)
        print(f"GV_SEED={seed} (replays this run)")
        code = emulate(results, seed)
        return results.write(OUT) if code is None else code
    except Exception as error:  # noqa: BLE001 - what participant code does wrong is an Outcome, not an exception
        traceback.print_exc()
        results.infrastructure_error(f"{type(error).__name__}: {error}")
        results.not_judged(table, "not judged: the grader failed")
        return results.write(OUT)


if __name__ == "__main__":
    raise SystemExit(main())
