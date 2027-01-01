#!/usr/bin/env python3
"""One graded UndaVerde evaluation of one level, in the order of labkit SANDBOX.md.  Exit 0 pass, 1 fail, 3 void.

    python3 -P /workspace/harness/trusted/tools/grade.py

The level is read from harness/level/LEVEL (written by the Dockerfile). Only the student's files of
that level are taken from the participant (src/seq.c, src/plan.c, src/control.c and from level 2
src/frame.c); every other file of the application is the harness's own copy.  They are built and the pure functions are run as the
participant user (labkit.sandbox, judged by labkit.hostjudge).  Every process of that user is
dead and the trusted files are compared before the seeds are drawn.  Then one run of four
controllers (60, 65 or 90 virtual s) is emulated, with one drawn seed at every level, and
judged by corridor.evaluate() from the trusted logs alone.  A check passes when it passes on all
four controllers.  A run that does not complete ends the evaluation.

A firmware that never sleeps is told by the instructions its controller has executed: a run is
stopped and fails when a controller has been busy more than BUSY_LIMIT of the virtual time so
far (looked at every tenth of the run).  Processor seconds move with the node's load, so
reaching the processor budget of a run (a constant per level) blames nobody once a mark has
shown the shares: the evaluation is void.  A loop that yields instead of sleeping is emulated so
slowly that no mark is reached; a budget stop with no mark, before half of the plan, fails.
The wall limits (of a run, and
BUILD_LIMIT_S of the build), fewer than MIN_WALL_S left for the run, a crash of the emulator and
a missing trusted END void it too: nothing is judged.

Environment, set outside the participant's files: UV_SEED=<n> flies that one seed.
UV_RUN_ANYWAY=1 runs the emulation after a red host suite (mutant packs only; results.run_info
says so).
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
sys.path[:0] = [str(HERE), str(TRUSTED / "native"), str(TRUSTED / "model"),
                os.environ.get("LABKIT_DIR", "/opt/labkit")]

import corridor  # noqa: E402
import gen_resc  # noqa: E402
import logparse  # noqa: E402
import suite  # noqa: E402
import table  # noqa: E402
import tickwatch  # noqa: E402
from labkit import Results, completion  # noqa: E402
from labkit.hostjudge import build_producer, judge, not_built  # noqa: E402
from labkit.resc import run_renode  # noqa: E402
from labkit.sandbox import FetchError, Manifest, Limits, Sandbox, SandboxError  # noqa: E402

WORKSPACE = Path("/workspace")
FIRMWARE = WORKSPACE / "firmware"
OUT = WORKSPACE / "output"
SCRIPTS = WORKSPACE / "scripts"
HARNESS_ROOT = TRUSTED.parent  # /workspace/harness in the image
QUICK = ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk", "/opt/zephyr-venv")
BOARD = "stm32f4_disco"
SCENARIO = "stm32f4-undaverde"
TITLE = "UndaVerde: a green wave on a boulevard"
L1_FILES = ("src/seq.c", "src/plan.c", "src/control.c")
STUDENT_FILES = {1: L1_FILES, 2: L1_FILES + ("src/frame.c",), 3: L1_FILES + ("src/frame.c",)}
MAX_FILE_BYTES = 1 << 20
RUNS_PER_EVALUATION = {1: 1, 2: 1, 3: 1}
# The share of the virtual time a controller's processor may be busy, from the start of the run to a mark.
BUSY_LIMIT = 0.6
# Processor seconds of one run, never cut: 1.5 times the most the reference took on a loaded node
# (152, 207 and 282 s, uv18).  A firmware that never sleeps is stopped by BUSY_LIMIT, or never reaches
# the first mark: a k_yield() loop had come 1.1 virtual s after 230 s (uv19).
CPU_BUDGET_S = {1: 230.0, 2: 315.0, 3: 425.0}
# What the reference took in the uv18 and uv18s runs, for the text of a void at the budget.
REFERENCE_CPU_S = {1: (121, 152), 2: (141, 207), 3: (192, 282)}
# The wall limit of a run is this many times its budget, or what is left of the evaluation.  Up to
# uv17 it was what was left of 290 s: about 255 s at level 3, where right firmware takes 205 to
# 235 s on a loaded node, and 2 of 11 old submissions were void for it on 31 Dec 2026.
WALL_FACTOR = 1.5
EVAL_LIMIT_S = 600.0        # only against an evaluation that hangs; the reference needs 230 to 260 s
MIN_WALL_S = 30.0           # with less left no run is started
NOT_JUDGED = "The evaluation was not judged and may be run again."
BUILD_LIMIT_S = 120.0       # the reference builds in 17 s
SYSTICK_RELOAD = corridor.systick_reload()


def level_of_image() -> int:
    return int((HARNESS_ROOT / "level" / "LEVEL").read_text(encoding="ascii"))


class Platform(Exception):
    """The platform could not finish the evaluation: nothing is judged."""


def run_limits(level: int, elapsed_s: float) -> tuple[float, float]:
    """(processor budget, wall limit) of a run that starts elapsed_s into the evaluation.

    The budget is the level's whatever the time; only the wall limit shrinks.
    """
    budget = CPU_BUDGET_S[level]
    wall = min(budget * WALL_FACTOR, EVAL_LIMIT_S - elapsed_s)
    return budget, wall


def assemble(given_tree: Path, firmware: Path, work: Path, level: int = 1) -> tuple[Path, str]:
    """The harness's application with the participant's files of the level.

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


def participant_steps(results: Results, app: Path, work: Path, cases: list, run_anyway: bool,
                      wall: dict, level: int) -> str:
    """Build the files and run the host suite as the participant user.  Returns the red stage."""
    given = HARNESS_ROOT / "level" / "firmware"
    with Sandbox(hide=[HARNESS_ROOT, work], protect=[SCRIPTS, OUT]) as box:
        box.put(app, "app")
        build = box.run(["west", "build", "-p", "always", "-b", BOARD, "-d", "build", "app", "--",
                         f"-DUSER_CACHE_DIR={box.work}/home/zcache"], limits=Limits(wall_s=BUILD_LIMIT_S))
        wall["build"] = round(build.seconds, 1)
        (OUT / "build.log").write_bytes(build.output)
        if build.timed_out:
            raise Platform(f"the build was stopped at {BUILD_LIMIT_S:.0f} s. The reference builds in 17 s: a build "
                           "this slow is not the participant's doing unless they changed the build, which they "
                           f"cannot. {NOT_JUDGED}")
        results.build(build.ok, seconds=build.seconds, log_path=OUT / "build.log")
        ok = build.ok
        names = STUDENT_FILES[level]
        detail = f"the {len(names)} files built" if ok else next(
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
        pure = ["app/src/seq.c", "app/src/plan.c"] + (["app/src/frame.c"] if level >= 2 else [])
        made = build_producer(box, TRUSTED / "native" / "driver.c", pure,
                              include=["app/include"],
                              given=[given / "include" / "corridor.h", given / "include" / "cfg.h"],
                              cflags=("-std=gnu11", "-O1", "-Wall", f"-DUV_LEVEL={level}"))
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


def keep_evidence(folder: Path, name: str) -> None:
    """The run's trusted logs, plans and consoles to the output directory."""
    out = OUT / name
    (out / "plan").mkdir(parents=True, exist_ok=True)
    for path in sorted(folder.glob("*.log")):
        shutil.copyfile(path, out / path.name)
    for path in sorted((folder / "plan").glob("*.plan")):
        shutil.copyfile(path, out / "plan" / path.name)


def reached_s(folder: Path) -> float:
    """The virtual time of the last complete line of the trusted logs of a run.

    lamps and io are the signal heads', bus and centre the centre model's (level 1 writes bus.log
    at the planned end only).  Their stamps are the emulator's clock when the line was written;
    a console, which the firmware writes, is not read (docs/TRUSTED.md).
    """
    last = 0
    for name in [f"{kind}{i}" for kind in ("lamps", "io") for i in range(4)] + ["bus", "centre"]:
        try:
            raw = (folder / f"{name}.log").read_bytes()
        except OSError:
            continue
        lines = raw[: raw.rfind(b"\n") + 1].split(b"\n")
        stamp = re.match(rb"(\d+) ", lines[-2]) if len(lines) > 1 else None
        if stamp:
            last = max(last, int(stamp[1]))
    return last / 1e6


def stopped_at_budget(results: Results, done: dict, folder: Path, seed: int, level: int) -> int:
    """Void, unless no mark was reached: then BUSY_LIMIT never saw the firmware and less than half fails."""
    planned, reached = corridor.END_US[level] / 1e6, reached_s(folder)
    if not done.get("busy") and reached < planned / 2:
        record(results, "run-completes", False,
               f"seed {seed}: the simulation used {done['cpu_seconds']:.0f} s of processor time and had reached "
               f"{reached:.1f} of {planned:.0f} virtual seconds; firmware that never sleeps makes a simulation this slow",
               at=[reached], hint="Look for a loop that polls the clock or a register without sleeping.")
        return results.stop_after("emulated run", table.table(level), OUT)
    low, high = REFERENCE_CPU_S[level]
    results.infrastructure_error(
        f"seed {seed}: the simulation used {done['cpu_seconds']:.0f} s of processor time, its limit, and had "
        f"reached {reached:.1f} of {planned:.0f} virtual seconds. The busy limit had not stopped the run, so the "
        "grading machine was probably busy: run it again. If this happens every time, your firmware keeps the "
        f"processor busy somewhere: the reference solution usually uses {low} to {high} s of processor time. "
        f"{NOT_JUDGED}", t=reached)
    results.not_judged(table.table(level), "not judged: the run was stopped at its processor budget")
    return results.write(OUT)


# The machines that run the participant's firmware (gen_resc.py); "centre", from level 2 on, is ours.
PARTICIPANTS = r"c[0-3]"


def emulate_one(results: Results, seed: int, folder: Path, elf: Path, name: str, wall: dict,
                level: int, started: float):
    """One run.  (LogRun, ending text), or the exit code of an evaluation that ends here."""
    if EVAL_LIMIT_S - (time.monotonic() - started) < MIN_WALL_S:
        results.infrastructure_error(
            f"seed {seed}: no run was flown: the build took {wall.get('build', 0):.0f} s and the host suite "
            f"{wall.get('host', 0):.0f} s, and less than {MIN_WALL_S:.0f} s of the {EVAL_LIMIT_S:.0f} s of an "
            f"evaluation were left. {NOT_JUDGED}")
        results.not_judged(table.table(level), "not judged: no time was left for the emulated run")
        return results.write(OUT)
    corridor.write_plan(folder / "plan", seed, level)
    resc = gen_resc.write_from_plan(plan=folder / "plan", elf_ctl=elf, out=folder, base_plan=True)
    logs = [folder / f"{kind}{i}.log" for kind in ("lamps", "io", "console", "tick") for i in range(4)]
    budget, limit = run_limits(level, time.monotonic() - started)
    # run_renode takes a budget below the wall limit only.  When less wall time than the budget is
    # left, the processor seconds are compared after the run: the budget stays what it is.
    watched = budget if budget < limit else None
    done = run_renode(resc, folder / "renode.log", timeout_s=limit, cpu_budget_s=watched,
                      outputs=logs, busy_limit=BUSY_LIMIT)
    if watched is None:
        done.update(cpu_budget_seconds=budget, cpu_exceeded=done["cpu_seconds"] > budget)
    print(f"renode {name} seed {seed}: {done}")
    wall[name] = done["wall_seconds"]
    keep_evidence(folder, name)
    results.run_info(**{f"renode_cpu_seconds_{name}": done["cpu_seconds"],
                        f"renode_cpu_budget_{name}": budget,
                        f"renode_busy_{name}": done.get("busy", {}),
                        f"renode_slice_cpu_{name}": done.get("slice_cpu", []),
                        f"renode_open_cpu_{name}": done.get("open_cpu"),
                        f"renode_slice_busy_{name}": done.get("slice_busy", {})})
    results.log(f"{name} controller 0 console", folder / "console0.log", tail_lines=40)
    complete = done["exit_code"] == 0 and done["end_reached"] and not done["timed_out"]
    stopped = done["cpu_exceeded"] and not complete
    done["cpu_exceeded"] = stopped  # a run that reached its end was not stopped: it is judged
    ending = completion.judge(done, [
        completion.TrustedLog(f"seed {seed} controller {i} {kind} log", folder / f"{kind}{i}.log",
                              end=r"\d+ END", reached=False)
        for kind in ("lamps", "io") for i in range(4)] + ([
        completion.TrustedLog(f"seed {seed} {kind} log", folder / f"{kind}.log", end=r"\d+ END",
                              reached=False)
        for kind in ("bus", "centre")] if level >= 2 else []), participants=PARTICIPANTS)
    # A budget stop is the firmware's when labkit finds a controller awake, or the run turned dear for good
    # (a loop that begins late, resets without end); any other one is read by stopped_at_budget.
    if stopped and not (ending.cause == "firmware" and done.get("busy")):
        return stopped_at_budget(results, done, folder, seed, level)
    if ending.cause == "firmware":
        text = f"seed {seed}: {ending.text}"
        record(results, "run-completes", False, text, evidence=ending.evidence,
               at=[ending.reached_s or 0.0])
        return results.stop_after("emulated run", table.table(level), OUT)
    if ending.cause == "platform":
        stopped = (f". The wall limit of this run was {limit:.0f} s; a wall limit is the platform's, not "
                   "the firmware's" if done["timed_out"] else "")
        results.infrastructure_error(f"seed {seed}: {ending.text}{stopped}. {NOT_JUDGED}",
                                     events=ending.evidence)
        results.not_judged(table.table(level), "not judged: the emulated run did not finish")
        return results.write(OUT)
    try:
        run = corridor.LogRun(folder, seed, level)
        run.systick_writes = [tickwatch.read(folder / f"tick{i}.log") for i in range(4)]
    except ValueError as error:  # logparse.LogParseError is one
        results.infrastructure_error(f"seed {seed}: a trusted log cannot be read: {error}")
        results.not_judged(table.table(level), "not judged: a trusted log cannot be read")
        return results.write(OUT)
    return run, ending.text


WORST_IS_SMALLEST = ("min_green_min", "wave_width_ratio", "wave_width_min_ms")


def _passed_detail(check: str, worst: dict) -> str:
    """What a passing check measured, the worst of all controllers and runs."""
    text = {
        "startup-sequence": [("startup_latency", "flashing began {:.1f} ms after boot (limit 500)")],
        "phase-order": [("yellow_dev", "yellow off by {:.2f} ms (limit 15)"),
                        ("allred_dev", "all red off by {:.2f} ms (limit 10)")],
        "min-green": [("min_green_min", "shortest green {:.1f} ms (at least 1000)")],
        "cycle-split": [("split_dev", "MAIN green off by {:.2f} ms (limit 30)"),
                        ("cycle_dev", "cycle off by {:.2f} ms (limit 20)")],
        "pedestrian": [("ped_delay", "walk after at most {:.3f} cycles (limit 1)"),
                       ("walk_dev", "walk off by {:.2f} ms (limit 15)"),
                       ("clear_dev", "clearance off by {:.2f} ms (limit 10)")],
        "corridor-offset": [("corridor_offset", "MAIN green off its offset by {:.2f} ms (limit 5)")],
        "slew-limit": [("slew_cycle_change", "cycle length changed by {:.2f} ms (limit 6)")],
        "green-wave": [("wave_width_ratio", "narrowest band {:.3f} of MAIN green (at least 0.75)"),
                       ("wave_start", "band begins {:+.1f} ms after the platoon (limit 8)")],
        "holdover-silence": [("holdover_offset", "off its offset by {:.2f} ms in the silence (limit 5)")],
        "fail-safe-flash": [("fault_response", "flashing {:.1f} ms after the fault (limit 200)")],
        "plan-change": [("plan_change_time", "new plan after {:.3f} of the two cycles allowed (limit 1)")],
        "preemption": [("preempt_response", "commanded green after {:.0f} ms (limit 2500)"),
                       ("recovery_time", "back after {:.3f} of the two cycles allowed (limit 1)")],
    }.get(check, [])
    parts = [fmt.format(worst[key]) for key, fmt in text if key in worst]
    return "all four controllers" + (": " + "; ".join(parts) if parts else "")


def record_runs(results: Results, runs: list, level: int = 1) -> None:
    """Judge every run; a check fails when it fails on any controller of any run."""
    failed, voided, reasons, worst, ticks = set(), {}, {}, {}, []
    for seed, run, _ in runs:
        bad, metrics = corridor.evaluate(run)
        failed |= bad
        for check in metrics.get("_void", []):
            voided[check] = f"seed {seed}: {check} had nothing to judge"
        for check, texts in metrics.get("_reasons", {}).items():
            reasons.setdefault(check, []).extend(f"seed {seed}, {text}" for text in texts)
        for key, value in metrics.items():
            if key.startswith("_"):
                continue
            keep = min if key in WORST_IS_SMALLEST else max
            worst[key] = keep(value, worst.get(key, value))
        for i, (at_end, writes) in enumerate(zip(run.systick_reload, run.systick_writes)):
            text = tickwatch.problem(writes, SYSTICK_RELOAD)
            if at_end != SYSTICK_RELOAD:
                text = f"SysTick reload changed ({at_end}, expected {SYSTICK_RELOAD})" + (f"; {text}" if text else "")
            if text:
                ticks.append(f"seed {seed}, controller {i}: {text}")
    end_s = corridor.END_US[level] / 1e6
    if voided and not failed and not ticks:
        results.infrastructure_error("; ".join(sorted(voided.values()))[:500])
        results.not_judged(table.table(level), "not judged: the run could not be judged")
        return
    if ticks:
        record(results, "run-completes", False, "; ".join(ticks[:4]), evidence=ticks[:12], at=[end_s])
    else:
        record(results, "run-completes", True,
               "; ".join(f"seed {seed}: {text}" for seed, _, text in runs)
               + f"; SysTick reload {SYSTICK_RELOAD} on every controller, written at start-up only")
    for check in table.run_checks(level):
        if check in failed:
            texts = reasons.get(check) or ["failed with no recorded reason"]
            found = re.search(r"\(at ([0-9.]+) s\)", texts[0])
            record(results, check, False, "; ".join(texts[:4]), evidence=texts[:12],
                   at=[float(found[1]) if found else end_s])
        elif check not in voided:
            record(results, check, True, _passed_detail(check, worst))
    results.run_info(worst=worst)
    if voided:
        results.run_info(not_judged=voided)


def seeds(level: int = 1) -> list[int]:
    if os.environ.get("UV_SEED"):
        return [int(os.environ["UV_SEED"])]
    drawn: set[int] = set()
    while len(drawn) < RUNS_PER_EVALUATION[level]:
        drawn.add(secrets.randbelow(2**31 - 1) + 1)
    return sorted(drawn)


def emulate(results: Results, work: Path, wall: dict, level: int, started: float) -> int | None:
    drawn = seeds(level)
    print(f"seeds {drawn} (UV_SEED=<n> replays one)")
    results.run_info(seeds=drawn)
    runs = []
    for k, seed in enumerate(drawn, 1):
        outcome = emulate_one(results, seed, work / "eval" / f"run{k}", work / "fw.elf", f"run{k}", wall,
                              level, started)
        if isinstance(outcome, int):
            return outcome
        runs.append((seed, *outcome))
    record_runs(results, runs, level)
    return None


def main() -> int:
    started = time.monotonic()
    level = level_of_image()
    results = Results(SCENARIO, f"{TITLE}, level {level}", variant=f"level-{level}")
    results.baseline(table.BASELINE)
    run_anyway = os.environ.get("UV_RUN_ANYWAY") == "1"
    results.run_info(level=level, matrix_only=(
        "UV_RUN_ANYWAY=1: a red host suite does not end this run" if run_anyway else ""))
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html"):
        (OUT / name).unlink(missing_ok=True)
    work = Path(tempfile.mkdtemp(prefix="undaverde-"))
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
        app, refused = assemble(HARNESS_ROOT / "level" / "firmware", FIRMWARE, work, level)
        if refused:
            results.build(False)
            record(results, "build", False, refused)
            record_trusted(results, manifest)
            results.stop_after("build", rows, OUT)
            return finish()
        red = participant_steps(results, app, work, cases, run_anyway, wall, level)
        if not record_trusted(results, manifest):
            red = red or "comparison of the trusted files"
        if red:
            results.stop_after(red, rows, OUT)
            return finish()
        results.firmware(work / "fw.elf")
        # The seeds are drawn now, when nothing that ran for the participant is alive.
        return finish(emulate(results, work, wall, level, started))
    except Platform as error:
        results.infrastructure_error(str(error))
        results.not_judged(rows, "not judged: the platform did not finish the evaluation")
        return finish()
    except SandboxError as error:
        traceback.print_exc()
        results.infrastructure_error(f"SandboxError: {error}")
        results.not_judged(rows, "not judged: the platform could not give a guarantee")
        return finish()
    except Exception as error:  # noqa: BLE001 - the grader's own instrument failed
        traceback.print_exc()
        results.infrastructure_error(f"{type(error).__name__}: {error}")
        results.not_judged(rows, "not judged: the grader failed")
        return finish()


if __name__ == "__main__":
    raise SystemExit(main())
