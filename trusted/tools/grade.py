#!/usr/bin/env python3
"""One graded UndaVerde level 1 evaluation, in the order of labkit SANDBOX.md.  Exit 0 pass, 1 fail, 3 void.

    python3 -P /workspace/harness/trusted/tools/grade.py

Only src/seq.c, src/plan.c and src/control.c are taken from the participant; every other file of
the application is the harness's own copy.  They are built and the pure functions are run as the
participant user (labkit.sandbox, judged by labkit.hostjudge).  Every process of that user is
dead and the trusted files are compared before the seeds are drawn.  Then one 60 s run of four
controllers is emulated per seed and judged by corridor.evaluate() from the trusted logs alone.
A check passes when it passes on all four controllers in every run.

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
TITLE = "UndaVerde: a green wave on a boulevard, level 1"
LEVEL = 1
STUDENT_FILES = ("src/seq.c", "src/plan.c", "src/control.c")
MAX_FILE_BYTES = 1 << 20
RUNS_PER_EVALUATION = 2     # SPEC section 8: one evaluation within 300 s wall
# Per run.  The reference used 93 s of processor time on the image (uv09-ref-s1); the budget is
# about three times that, so firmware that never sleeps is stopped and fails run-completes.
CPU_BUDGET_S, WALL_LIMIT_S = 300.0, 450.0
SYSTICK_RELOAD = corridor.systick_reload()


def assemble(given_tree: Path, firmware: Path, work: Path) -> tuple[Path, str]:
    """The harness's application with the participant's three files.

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


def participant_steps(results: Results, app: Path, work: Path, cases: list, run_anyway: bool,
                      wall: dict) -> str:
    """Build the files and run the host suite as the participant user.  Returns the red stage."""
    given = HARNESS_ROOT / "level" / "firmware"
    with Sandbox(hide=[HARNESS_ROOT, work], protect=[SCRIPTS, OUT]) as box:
        box.put(app, "app")
        build = box.run(["west", "build", "-p", "always", "-b", BOARD, "-d", "build", "app", "--",
                         f"-DUSER_CACHE_DIR={box.work}/home/zcache"], limits=Limits(wall_s=600.0))
        wall["build"] = round(build.seconds, 1)
        (OUT / "build.log").write_bytes(build.output)
        results.build(build.ok, seconds=build.seconds, log_path=OUT / "build.log")
        ok = build.ok
        detail = "the three files built" if ok else next(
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
        made = build_producer(box, TRUSTED / "native" / "driver.c", ["app/src/seq.c", "app/src/plan.c"],
                              include=["app/include"],
                              given=[given / "include" / "corridor.h", given / "include" / "cfg.h"],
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


def keep_evidence(folder: Path, name: str) -> None:
    """The run's trusted logs, plans and consoles to the output directory."""
    out = OUT / name
    (out / "plan").mkdir(parents=True, exist_ok=True)
    for path in sorted(folder.glob("*.log")):
        shutil.copyfile(path, out / path.name)
    for path in sorted((folder / "plan").glob("*.plan")):
        shutil.copyfile(path, out / "plan" / path.name)


def emulate_one(results: Results, seed: int, folder: Path, elf: Path, name: str, wall: dict):
    """One 60 s run.  (LogRun, ending text), or the exit code of an evaluation that ends here."""
    corridor.write_plan(folder / "plan", seed, LEVEL)
    resc = gen_resc.write_from_plan(plan=folder / "plan", elf_ctl=elf, out=folder, base_plan=True)
    logs = [folder / f"{kind}{i}.log" for kind in ("lamps", "io", "console", "tick") for i in range(4)]
    done = run_renode(resc, folder / "renode.log", timeout_s=WALL_LIMIT_S, cpu_budget_s=CPU_BUDGET_S,
                      outputs=logs)
    print(f"renode {name} seed {seed}: {done}")
    wall[name] = done["wall_seconds"]
    keep_evidence(folder, name)
    results.run_info(**{f"renode_cpu_seconds_{name}": done["cpu_seconds"]})
    results.log(f"{name} controller 0 console", folder / "console0.log", tail_lines=40)
    ending = completion.judge(done, [
        completion.TrustedLog(f"seed {seed} controller {i} {kind} log", folder / f"{kind}{i}.log",
                              end=r"\d+ END", reached=False)
        for kind in ("lamps", "io") for i in range(4)])
    if ending.cause == "firmware":
        record(results, "run-completes", False, f"seed {seed}: {ending.text}", evidence=ending.evidence,
               at=[ending.reached_s or 0.0])
        return results.stop_after("emulated run", table.table(), OUT)
    if ending.cause == "platform":
        results.infrastructure_error(f"seed {seed}: {ending.text}", events=ending.evidence)
        results.not_judged(table.table(), "not judged: the emulated run did not finish")
        return results.write(OUT)
    try:
        run = corridor.LogRun(folder, seed, LEVEL)
        run.systick_writes = [tickwatch.read(folder / f"tick{i}.log") for i in range(4)]
    except ValueError as error:  # logparse.LogParseError is one
        results.infrastructure_error(f"seed {seed}: a trusted log cannot be read: {error}")
        results.not_judged(table.table(), "not judged: a trusted log cannot be read")
        return results.write(OUT)
    return run, ending.text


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
    }.get(check, [])
    parts = [fmt.format(worst[key]) for key, fmt in text if key in worst]
    return "all four controllers" + (": " + "; ".join(parts) if parts else "")


def record_runs(results: Results, runs: list) -> None:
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
            keep = min if key == "min_green_min" else max
            worst[key] = keep(value, worst.get(key, value))
        for i, (at_end, writes) in enumerate(zip(run.systick_reload, run.systick_writes)):
            text = tickwatch.problem(writes, SYSTICK_RELOAD)
            if at_end != SYSTICK_RELOAD:
                text = f"SysTick reload changed ({at_end}, expected {SYSTICK_RELOAD})" + (f"; {text}" if text else "")
            if text:
                ticks.append(f"seed {seed}, controller {i}: {text}")
    if voided and not failed and not ticks:
        results.infrastructure_error("; ".join(sorted(voided.values()))[:500])
        results.not_judged(table.table(), "not judged: the run could not be judged")
        return
    if ticks:
        record(results, "run-completes", False, "; ".join(ticks[:4]), evidence=ticks[:12], at=[60.0])
    else:
        record(results, "run-completes", True,
               "; ".join(f"seed {seed}: {text}" for seed, _, text in runs)
               + f"; SysTick reload {SYSTICK_RELOAD} on every controller, written at start-up only")
    for check in table.RUN_CHECKS:
        if check in failed:
            texts = reasons.get(check) or ["failed with no recorded reason"]
            found = re.search(r"\(at ([0-9.]+) s\)", texts[0])
            record(results, check, False, "; ".join(texts[:4]), evidence=texts[:12],
                   at=[float(found[1]) if found else 60.0])
        elif check not in voided:
            record(results, check, True, _passed_detail(check, worst))
    results.run_info(worst=worst)
    if voided:
        results.run_info(not_judged=voided)


def seeds() -> list[int]:
    if os.environ.get("UV_SEED"):
        return [int(os.environ["UV_SEED"])]
    drawn: set[int] = set()
    while len(drawn) < RUNS_PER_EVALUATION:
        drawn.add(secrets.randbelow(2**31 - 1) + 1)
    return sorted(drawn)


def emulate(results: Results, work: Path, wall: dict) -> int | None:
    drawn = seeds()
    print(f"seeds {drawn} (UV_SEED=<n> replays one)")
    results.run_info(seeds=drawn)
    runs = []
    for k, seed in enumerate(drawn, 1):
        outcome = emulate_one(results, seed, work / "eval" / f"run{k}", work / "fw.elf", f"run{k}", wall)
        if isinstance(outcome, int):
            return outcome
        runs.append((seed, *outcome))
    record_runs(results, runs)
    return None


def main() -> int:
    started = time.monotonic()
    results = Results(SCENARIO, TITLE, variant=f"level-{LEVEL}")
    results.baseline(table.BASELINE)
    run_anyway = os.environ.get("UV_RUN_ANYWAY") == "1"
    results.run_info(level=LEVEL, matrix_only=(
        "UV_RUN_ANYWAY=1: a red host suite does not end this run" if run_anyway else ""))
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html"):
        (OUT / name).unlink(missing_ok=True)
    work = Path(tempfile.mkdtemp(prefix="undaverde-"))
    wall: dict = {}
    rows = table.table()

    def finish(code: int | None = None) -> int:
        wall["total"] = round(time.monotonic() - started, 1)
        results.run_info(wall_seconds=wall)
        print(f"wall seconds: {wall}")
        again = results.write(OUT)
        return again if code is None else code

    try:
        cases = suite.cases(random.Random(secrets.randbits(64)))
        trusted_paths = [p for p in (HARNESS_ROOT, SCRIPTS, "/opt/labkit") if Path(p).exists()]
        manifest = Manifest.take(trusted_paths, quick=[p for p in QUICK if Path(p).exists()])
        app, refused = assemble(HARNESS_ROOT / "level" / "firmware", FIRMWARE, work)
        if refused:
            results.build(False)
            record(results, "build", False, refused)
            record_trusted(results, manifest)
            results.stop_after("build", rows, OUT)
            return finish()
        red = participant_steps(results, app, work, cases, run_anyway, wall)
        if not record_trusted(results, manifest):
            red = red or "comparison of the trusted files"
        if red:
            results.stop_after(red, rows, OUT)
            return finish()
        results.firmware(work / "fw.elf")
        # The seeds are drawn now, when nothing that ran for the participant is alive.
        return finish(emulate(results, work, wall))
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
