#!/usr/bin/env python3
"""One graded MedPanel run, in the order of labkit's SANDBOX.md. Exit 0 pass, 1 fail, 3 void.

    python3 -P /workspace/harness/tools/grade.py

Build and host suite run as another user in a Sandbox; then the trusted files are compared;
then the seed is drawn and the plan written; then Renode flies the participant's ELF against
PanelPlant.cs; then labkit.completion and judge.judge decide the checks.

Environment, set by the staff and never by the participant's files: MP_FIRMWARE (default
/workspace/firmware), MP_OUT (default /workspace/output), MP_LEVEL or the file level/LEVEL
(default 1), MP_SEED replays a draw, MP_RUN_ANYWAY=1 flies after a red host suite (mutant matrix
only; results.json then says run_anyway: true), MP_WALL_LIMIT_S overrides the 240 s wall limit.
"""

from __future__ import annotations

import os
import random
import secrets
import shutil
import sys
import traceback
from pathlib import Path

HARNESS = Path(__file__).resolve().parents[1]
# judge.py and gen_plan.py look for panel.py under trusted/model (the staged tree layout); in
# the image the model lives beside the tools under the harness, so name it through MP_HUB.
os.environ.setdefault("MP_HUB", str(HARNESS / "model"))
sys.path[:0] = [str(HARNESS / part) for part in ("tools", "model", "native")] + [os.environ.get("LABKIT_DIR", "/opt/labkit")]

import checks  # noqa: E402
import gen_plan  # noqa: E402
import panel  # noqa: E402
import suite  # noqa: E402
from labkit import Results as LabkitResults, completion  # noqa: E402
from labkit.hostjudge import build_producer, judge, not_built  # noqa: E402
from labkit.resc import Resc, run_renode  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox  # noqa: E402

FIRMWARE = Path(os.environ.get("MP_FIRMWARE", "/workspace/firmware"))
OUT = Path(os.environ.get("MP_OUT", "/workspace/output"))
WORK = Path(os.environ.get("MP_WORK", "/tmp/mpgrade"))
LEVEL_FILE = HARNESS / "level" / "LEVEL"
LEVEL = int(os.environ.get("MP_LEVEL") or (LEVEL_FILE.read_text().strip() if LEVEL_FILE.is_file() else "1"))
GIVEN = HARNESS / "given"
QUICK = ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk", "/opt/zephyr-venv")
# The budget is three times the dearest accepted row of the image of record (mp16mx), rounded up to
# the next 10 s: 14.301 s at level 1 (raw_irq@s2) and 13.763 s at level 2 (poll_5ms@s2), so 50 s at
# both levels (old 80 s was 5.6x and above five times). Every accepted design waits with
# mp_sleep_us; the statement says an awake wait is stopped before half of the plan, so the run
# script also sets labkit's busy limit. The wall limit stays 240 s, well above the budget, so a
# loaded node never ends a run by the clock first. docs/mp17-prediction.md has the arithmetic.
WALL_LIMIT_S = float(os.environ.get("MP_WALL_LIMIT_S", "240"))
CPU_BUDGET_S = {1: 50, 2: 50}
BUSY_LIMIT = 0.6


class Results(LabkitResults):
    """labkit's Results with the scenario's evidence file named in results.json."""

    def to_dict(self) -> dict:
        doc = super().to_dict()
        doc["evidence_files"] = ["panel.log"]
        return doc


def assemble(work: Path) -> Path:
    """The participant's tree with the given harness files put back in place."""
    app = work / "app"
    shutil.copytree(FIRMWARE, app, symlinks=True, ignore=shutil.ignore_patterns("build", ".git"))
    for path in sorted(GIVEN.rglob("*")):
        target = app / path.relative_to(GIVEN)
        if path.is_dir():
            if target.is_symlink() or (target.exists() and not target.is_dir()):
                target.unlink()
            target.mkdir(exist_ok=True)
        else:
            if target.is_symlink() or target.is_file():
                target.unlink()
            elif target.is_dir():
                shutil.rmtree(target)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
    return app


def add(results: Results, id_: str, ok: bool, detail: str, **more) -> None:
    group, weight, title = checks.TABLE[id_]
    results.check(id_, title, ok, group=group, weight=weight, detail=detail, **more)


def participant_steps(results: Results, app: Path, cases: list, run_anyway: bool) -> str:
    """Build and host suite as the participant user. Return the red stage, or ''."""
    with Sandbox(hide=[HARNESS, WORK], protect=[OUT]) as box:
        box.put(app, "app")
        build = box.run(["west", "build", "-p", "always", "-b", "stm32f4_disco", "-d", "build", "app", "--",
                         f"-DUSER_CACHE_DIR={box.work}/home/zcache"], limits=Limits(wall_s=600.0))
        (OUT / "build.log").write_bytes(build.output)
        results.build(build.ok, seconds=build.seconds, log_path=OUT / "build.log")
        ok = build.ok
        text = "the firmware built" if ok else next(
            (row.strip() for row in build.text.splitlines() if "error:" in row or "undefined reference" in row),
            build.why())
        if ok:
            try:
                box.fetch("build/zephyr/zephyr.elf", WORK / "fw.elf", magic=b"\x7fELF")
            except FetchError as error:
                ok, text = False, f"the build left no usable ELF: {error}"
        add(results, "build", ok, text)
        if not ok:
            return "build"
        made = build_producer(
            box, HARNESS / "native/driver.c", ["app/src/mp_pure.c"],
            given=[GIVEN / "include/mp_pure.h", GIVEN / "include/medpanel.h"],
            include=["app/include", "app/src"],
            cflags=("-std=gnu11", "-O1", "-Wall", f"-DMP_LEVEL={LEVEL}"))
        verdict = judge(box, cases) if made.ok else not_built(cases, made)
        good = verdict.check(results, "host-tests", checks.TABLE["host-tests"][2], group="build",
                             weight=checks.TABLE["host-tests"][1],
                             hint="Each line names a case and what your function returned.")
        (OUT / "host_tests.log").write_text("".join(
            f"{'PASS' if r.ok else 'FAIL'} {r.id}{': ' + r.detail if r.detail else ''}\n"
            for r in verdict.results), encoding="utf-8")
    return "" if good or run_anyway else "host suite"


def write_script(elf: Path, plan_path: Path, work: Path, end_us: int) -> Path:
    resc = Resc()
    resc.include(str(HARNESS / "renode/PanelPlant.cs"))
    resc.raw("logLevel 3")
    resc.mach_create("n0")
    resc.raw("machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl")
    resc.raw("sysbus Unregister sysbus.fsmcBank1")
    resc.raw("sysbus Unregister sysbus.rom1")
    resc.raw("sysbus Unregister sysbus.rom2")
    resc.raw("sysbus.nvic Frequency 168000000")
    resc.raw('machine LoadPlatformDescriptionFromString "plant: Miscellaneous.PanelPlant @ sysbus '
             '0x50000000 { A -> gpioPortC@0; B -> gpioPortC@1; Silence -> gpioPortC@2; '
             'Ack -> gpioPortC@3; Push -> gpioPortC@4 }"')
    resc.raw('machine LoadPlatformDescriptionFromString "display: Miscellaneous.PanelDisplay @ spi1"')
    resc.raw('machine LoadPlatformDescriptionFromString "gpioPortA: { 4 -> display@0 }"')
    resc.raw('machine LoadPlatformDescriptionFromString "gpioPortB: { 5 -> plant@0; 6 -> plant@1 }"')
    resc.load_elf(str(elf))
    resc.raw('macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"')
    resc.uart_file("uart4", str(work / "console.log"))
    resc.raw(f'sysbus.plant LogPath "{work / "panel.log"}"')
    resc.raw(f'sysbus.plant Plan "{plan_path}"')
    resc.quantum(0.0001)
    resc.lift_realtime_hold()
    resc.serial_execution()
    planned_s = (end_us + 10_000) / 1_000_000
    resc.run_for(planned_s, marks=10, busy=("n0",))
    resc.raw("sysbus.plant Finish")
    resc.finish(planned_s=planned_s)
    return resc.write(work / "run.resc")


def emulate(results: Results, seed: int) -> int | None:
    """Draw the plan, fly Renode, judge its ending and the log. None: results still to write."""
    plan = panel.draw(LEVEL, seed)
    plan_path = WORK / "plan.txt"
    plan_path.write_text(gen_plan.model_text(plan), encoding="ascii")
    shutil.copyfile(plan_path, OUT / "plan.txt")
    script = write_script(WORK / "fw.elf", plan_path, WORK, int(plan["end"]))
    ran = run_renode(script, WORK / "renode.log", timeout_s=WALL_LIMIT_S, cpu_budget_s=CPU_BUDGET_S[LEVEL],
                     busy_limit=BUSY_LIMIT, args=("--disable-xwt", "--console", "--plain"),
                     hold_stdin=True)
    for name in ("panel.log", "console.log", "renode.log", "plan.txt", "run.resc"):
        if (WORK / name).is_file():
            shutil.copyfile(WORK / name, OUT / name)
    slices = {"renode_busy": ran.get("busy"), "renode_busy_last": ran.get("busy_last"),
              "renode_slice_cpu": ran.get("slice_cpu"), "renode_open_cpu": ran.get("open_cpu"),
              "renode_slice_busy": ran.get("slice_busy")}
    results.run_info(seed=seed, virtual_seconds=int(plan["end"]) / 1_000_000,
                     renode_exit=ran["exit_code"], renode_wall_seconds=ran["wall_seconds"],
                     renode_cpu_seconds=ran["cpu_seconds"], renode_busy_limit=BUSY_LIMIT,
                     **{k: v for k, v in slices.items() if v is not None})
    print(f"renode: {ran}")
    ended = completion.judge(
        ran,
        [completion.TrustedLog("plant", WORK / "panel.log", boot=r"^0 S ",
                               stamp=r"^(\d+) STAMP$", within_s=0.05, reached=False),
         completion.TrustedLog("plant end", WORK / "panel.log", end=r"^\d+ END$", reached=False),
         completion.TrustedLog("plant model", WORK / "renode.log", end=r".*PANEL_PLANT_FINISHED",
                               reached=False)],
        planned_s=int(plan["end"]) / 1_000_000)
    code = ended.stop(results, checks.table(LEVEL), OUT)
    if code is not None:
        return code
    from judge import read_log
    lines = read_log(WORK / "panel.log") if (WORK / "panel.log").is_file() else []
    verdict, why = checks.record(results, lines, plan, LEVEL)
    if verdict == "void":
        results.infrastructure_error(f"the panel log is void: {why}")
        results.not_judged(checks.table(LEVEL), "not judged: the panel log is void")
        return results.write(OUT)
    return None


def main() -> int:
    results = Results("medpanel", "MedPanel: an infusion pump's alarm panel", variant=f"level-{LEVEL}")
    run_anyway = os.environ.get("MP_RUN_ANYWAY") == "1"
    if run_anyway:
        results.run_info(run_anyway=True, matrix_only="MP_RUN_ANYWAY=1: a red host suite does not end this run")
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html"):
        (OUT / name).unlink(missing_ok=True)
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(mode=0o700)
    table = checks.table(LEVEL)
    try:
        cases = suite.cases(random.SystemRandom())
        app = assemble(WORK)
        trusted_paths = [HARNESS] + ([Path("/opt/labkit")] if Path("/opt/labkit").exists() else [])
        trusted = Manifest.take(trusted_paths, quick=[p for p in QUICK if Path(p).exists()])
        red = participant_steps(results, app, cases, run_anyway)
        if not trusted.check(results):
            red = red or "comparison of the trusted files"
        if red:
            return results.stop_after(red, table, OUT)
        results.firmware(WORK / "fw.elf")
        # Drawn now, when nothing that ran for the participant is alive.
        seed = int(os.environ.get("MP_SEED") or secrets.randbelow(2**31 - 1) + 1)
        print(f"MP_SEED={seed} (replays this run)")
        code = emulate(results, seed)
        return results.write(OUT) if code is None else code
    except Exception as error:  # noqa: BLE001 - platform failure is a void run, not a crash
        traceback.print_exc()
        results.infrastructure_error(f"{type(error).__name__}: {error}")
        results.not_judged(table, "not judged: the grader failed")
        return results.write(OUT)


if __name__ == "__main__":
    raise SystemExit(main())
