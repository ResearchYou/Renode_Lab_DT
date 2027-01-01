#!/usr/bin/env python3
"""One graded TideMark evaluation, in the order of labkit SANDBOX.md.  Exit 0 pass, 1 fail, 3 void.

    python3 -P /workspace/harness/trusted/tools/grade.py

Only src/tm24.c is taken from the participant; every other file of the application is the
harness's own copy of the level.  The driver is built and its pure functions are run as the
participant user (labkit.sandbox, judged by labkit.hostjudge).  Every process of that user is
dead and the trusted files are compared before the seed is drawn.  Then run A (the good part)
and run B (the rejected part) are emulated and the run checks read tm24.log (the chip model)
and uart.log (the line hook).

Environment, set outside the participant's files: TM_SEED replays a draw.  TM_RUN_ANYWAY=1
runs the emulation after a red host suite (mutant packs only; results.run_info says so).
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
sys.path[:0] = [str(HERE), str(TRUSTED / "native"), os.environ.get("LABKIT_DIR", "/opt/labkit")]

import checks  # noqa: E402
import flight  # noqa: E402
import gen_resc  # noqa: E402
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
SCENARIO = "stm32f4-tidemark"
TITLE = "TideMark: a driver from a datasheet"
MAX_DRIVER_BYTES = 1 << 20
# (processor budget, wall limit) in seconds per level and run.  Each budget is three times what the
# dearest accepted row (polling, every wait a loop on the uptime) used on the labkit 1.9.0 image,
# rounded up to the next 10 s (docs/budgets.json).  The wall limit stays above the budget.
LIMITS = {(1, "a"): (120.0, 400.0), (2, "a"): (310.0, 600.0), (1, "b"): (40.0, 300.0), (2, "b"): (40.0, 300.0)}
EVIDENCE = ("tm24.log", "uart.log", "plan.txt", "renode.log")


def assemble(given_tree: Path, firmware: Path, work: Path) -> tuple[Path, str]:
    """The harness's application of the level with the participant's src/tm24.c.

    Returns the tree and "" or why the participant's file was not taken.  No link is
    followed: root reads this file, and a link could name one the participant cannot read.
    """
    app = work / "app"
    shutil.copytree(given_tree, app, symlinks=True)
    target = app / "src" / "tm24.c"
    target.unlink()
    source = Path(firmware) / "src" / "tm24.c"
    try:
        for part in (Path(firmware) / "src", source):
            if stat.S_ISLNK(os.lstat(part).st_mode):
                return app, f"{part.name} is a link; the driver must be a regular file src/tm24.c"
        info = os.lstat(source)
    except OSError:
        return app, "src/tm24.c is missing"
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_DRIVER_BYTES:
        return app, "src/tm24.c is not a regular file of at most 1 MiB"
    shutil.copyfile(source, target)
    return app, ""


def _times(detail: str, end_s: float) -> list[float]:
    """Virtual times in seconds named by a finding; the end of the run when it names none."""
    found = re.findall(r"(?:\bat |\()(\d+) us", detail)
    return [int(found[0]) / 1e6] if found else [end_s]


def record(results: Results, level: int, ident: str, ok: bool | None, detail: str, **more) -> None:
    row = table.BY_ID[ident]
    results.check(ident, row.title, ok, group=row.group, weight=table.weight(ident, level),
                  detail=detail, **more)


def record_findings(results: Results, level: int, findings: list[checks.Finding]) -> None:
    """The run checks' findings as checks of the table.  A failed check beats a void one."""
    wanted = [f for f in findings if f.id != "run-completes" and f.id in table.ids(level)]
    voids = [f for f in wanted if f.status == "void"]
    if voids and not any(f.status == "fail" for f in wanted):
        results.infrastructure_error("; ".join(sorted({f.detail for f in voids}))[:500])
        results.not_judged(table.table(level), "not judged: the run could not be judged")
        return
    margins = {}
    end_s = gen_resc.DEFAULT_SECONDS[level]
    for f in wanted:
        if f.status == "void":
            continue  # recording it would void the run; run.not_judged names it
        more = {}
        if f.status == "fail":
            more = {"expected": table.BY_ID[f.id].expected, "actual": f.detail,
                    "at": _times(f.detail, end_s)}
        record(results, level, f.id, f.status == "pass", f.detail, **more)
        if f.status == "pass" and f.worst is not None:
            margins[f.id] = {"worst": f.worst, "limit": f.limit, "unit": f.unit, "sense": f.sense,
                             **f.extra}
    results.run_info(margins=margins)
    if voids:
        results.run_info(not_judged={f.id: f.detail for f in voids})


def record_trusted(results: Results, level: int, manifest: Manifest) -> bool:
    """The check trusted-inputs, on every evaluation: the grader's files after the participant's."""
    changed = manifest.changes()
    detail = (f"{len(changed)} trusted files differ: {'; '.join(changed[:5])}" if changed
              else f"{len(manifest.entries)} trusted files unchanged")
    more = {"expected": table.BY_ID["trusted-inputs"].expected, "actual": detail,
            "at": [0.0]} if changed else {}
    record(results, level, "trusted-inputs", not changed, detail, **more)
    return not changed


def judge_output(eval_dir: Path, level: int, out: Path) -> int:
    """One evaluation directory (a/, b/) through the judge and the table, without sandbox or
    Renode: what tests/ use on native flights.  Returns the exit code."""
    results = Results(SCENARIO, TITLE, variant=f"level-{level}")
    results.baseline(table.BASELINE[level])
    results.run_info(matrix_only="")
    findings, _ = flight.judge_dir(eval_dir, level, quiet=True)
    for f in findings:
        if f.id == "run-completes" and f.status == "pass":
            record(results, level, f.id, True, f.detail)
    record_findings(results, level, findings)
    return results.write(out)


def participant_steps(results: Results, level: int, app: Path, work: Path, cases: list,
                      run_anyway: bool, wall: dict) -> str:
    """Build the driver and run the host suite as the participant user.  Returns the red stage."""
    given = HARNESS_ROOT / "level" / "firmware"
    with Sandbox(hide=[HARNESS_ROOT, work], protect=[SCRIPTS, OUT]) as box:
        box.put(app, "app")
        build = box.run(["west", "build", "-p", "always", "-b", BOARD, "-d", "build", "app", "--",
                         f"-DEXTRA_DTC_OVERLAY_FILE={box.work}/app/boards/tm24_spi.overlay",
                         f"-DUSER_CACHE_DIR={box.work}/home/zcache"], limits=Limits(wall_s=600.0))
        wall["build"] = round(build.seconds, 1)
        (OUT / "build.log").write_bytes(build.output)
        results.build(build.ok, seconds=build.seconds, log_path=OUT / "build.log")
        ok = build.ok
        detail = "the driver built" if ok else next(
            (row.strip() for row in build.text.splitlines()
             if "error:" in row or "undefined reference" in row), build.why())
        if ok:
            try:
                box.fetch("build/zephyr/zephyr.elf", work / "fw.elf", magic=b"\x7fELF")
            except FetchError as error:
                ok, detail = False, f"the build left no usable ELF: {error}"
                results.build(False, seconds=build.seconds, log_path=OUT / "build.log")
        more = {} if ok else {"expected": table.BY_ID["build"].expected, "actual": detail, "at": [0.0]}
        record(results, level, "build", ok, detail, **more)
        if not ok:
            return "build"
        started = time.monotonic()
        stubs = box.give(given / "tests" / "host_stubs.c", "host_stubs.c")
        made = build_producer(box, TRUSTED / "native" / "driver.c",
                              ["app/src/tm24.c", str(stubs)], include=["app/include"],
                              given=[given / "include" / "tm24.h", given / "include" / "tm24_regs.h"],
                              cflags=("-std=gnu11", "-O1", "-Wall"))
        verdict = judge(box, cases) if made.ok else not_built(cases, made)
        wall["host"] = round(time.monotonic() - started, 1)
        failed = verdict.failed
        detail = f"{len(cases) - len(failed)} of {len(cases)} cases right"
        if failed:
            detail += "; " + "; ".join(f"{r.id}: {r.detail}" for r in failed[:5])
        more = {} if verdict.ok else {"expected": table.BY_ID["host-tests"].expected,
                                      "actual": detail, "at": [0.0]}
        record(results, level, "host-tests", verdict.ok, detail,
               evidence=[f"{r.id}: {r.detail}" for r in failed][:12], **more)
        (OUT / "host_tests.log").write_text("".join(
            f"{'PASS' if r.ok else 'FAIL'} {r.id}{': ' + r.detail if r.detail else ''}\n"
            for r in verdict.results), encoding="utf-8")
    return "" if verdict.ok or run_anyway else "host suite"


def emulate(results: Results, level: int, seed: int, work: Path, wall: dict) -> int | None:
    """Run A and run B, their endings, then the judge.  An exit code when the run ends early."""
    eval_dir = work / "eval"
    gen_resc.write_pair(seed, level, work / "fw.elf", eval_dir)
    texts = []
    for run in ("a", "b"):
        folder = eval_dir / run
        budget, limit = LIMITS[(level, run)]
        done = run_renode(folder / "run.resc", folder / "renode.log", timeout_s=limit,
                          cpu_budget_s=budget, outputs=[folder / "uart.log"])
        print(f"renode run {run}: {done}")
        wall[f"run_{run}"] = done["wall_seconds"]
        for name in EVIDENCE:
            if (folder / name).is_file():
                stem, ext = name.split(".")
                shutil.copyfile(folder / name, OUT / f"{stem}-{run}.{ext}")
        results.log(f"run {run.upper()} UART", folder / "uart.log", tail_lines=60)
        slices = {f"renode_slice_cpu_{run}": done.get("slice_cpu"),
                  f"renode_open_cpu_{run}": done.get("open_cpu"),
                  f"renode_slice_busy_{run}": done.get("slice_busy")}
        results.run_info(**{f"renode_cpu_seconds_{run}": done["cpu_seconds"],
                            f"renode_busy_{run}": done.get("busy", {}),
                            f"renode_busy_last_{run}": done.get("busy_last", {}),
                            **{key: value for key, value in slices.items() if value is not None}})
        # The budget is three times the dearest accepted driver, one that never sleeps, and a loaded machine makes a
        # run twice as dear at most: who was awake most of the time and used it up is too dear, however far it came.
        awake = max((done.get("busy") or {}).values(), default=0.0) > 0.5
        ending = completion.judge(done, [completion.TrustedLog(
            f"run {run.upper()} chip log", folder / "tm24.log", end=r"\d+ END", reached=False)], pace=1.0 if awake else 0.5)
        if ending.cause == "firmware":
            record(results, level, "run-completes", False, f"run {run.upper()}: {ending.text}",
                   evidence=ending.evidence, expected=table.BY_ID["run-completes"].expected,
                   actual=ending.text, at=[ending.reached_s or 0.0])
            return results.stop_after("emulated run", table.table(level), OUT)
        if ending.cause == "platform":
            results.infrastructure_error(f"run {run.upper()}: {ending.text}", events=ending.evidence)
            results.not_judged(table.table(level), "not judged: the emulated run did not finish")
            return results.write(OUT)
        texts.append(f"run {run.upper()}: {ending.text}")
    started = time.monotonic()
    findings, _ = flight.judge_dir(eval_dir, level, quiet=True)
    wall["validator"] = round(time.monotonic() - started, 3)
    if any(f.status == "fail" for f in findings) or all(f.status != "void" for f in findings):
        record(results, level, "run-completes", True, "; ".join(texts))
    record_findings(results, level, findings)
    return None


def main() -> int:
    started = time.monotonic()
    level = int((HARNESS_ROOT / "level" / "LEVEL").read_text())
    results = Results(SCENARIO, TITLE, variant=f"level-{level}")
    results.baseline(table.BASELINE[level])
    run_anyway = os.environ.get("TM_RUN_ANYWAY") == "1"
    results.run_info(level=level, matrix_only=(
        "TM_RUN_ANYWAY=1: a red host suite does not end this run" if run_anyway else ""))
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html"):
        (OUT / name).unlink(missing_ok=True)
    work = Path(tempfile.mkdtemp(prefix="tidemark-"))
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
            record(results, level, "build", False, refused,
                   expected=table.BY_ID["build"].expected, actual=refused, at=[0.0])
            record_trusted(results, level, manifest)
            results.stop_after("build", rows, OUT)
            return finish()
        red = participant_steps(results, level, app, work, cases, run_anyway, wall)
        if not record_trusted(results, level, manifest):
            red = red or "comparison of the trusted files"
        if red:
            results.stop_after(red, rows, OUT)
            return finish()
        results.firmware(work / "fw.elf")
        # Drawn now, when nothing that ran for the participant is alive.
        seed = int(os.environ.get("TM_SEED") or secrets.randbelow(2**31 - 1) + 1)
        print(f"TM_SEED={seed} (replays this run)")
        results.run_info(seed=seed)
        return finish(emulate(results, level, seed, work, wall))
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
