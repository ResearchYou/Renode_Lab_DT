#!/usr/bin/env python3
"""One graded run, in the order of labkit's SANDBOX.md. Exit code 0 pass, 1 fail, 3 void.

    python3 -P /workspace/harness/tools/grade.py

Build and host suite run as another user; then every process of that user is dead and the grader's
files are compared; then the seed is drawn; then Renode runs. The verdict comes from the two logs
that GridClock wrote for each node, after the Python twin has reproduced both to the last byte.

Environment, set by the staff and never by the participant's files: GS_SEED replays a draw;
GS_RUN_ANYWAY=1 runs the emulation after a red host suite (mutant matrix only; the
results say that it was set); GS_ADVANCE=0 holds Renode to real time.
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
sys.path[:0] = [str(HARNESS / part) for part in ("tools", "model", "native")] + [os.environ.get("LABKIT_DIR", "/opt/labkit")]

import checks  # noqa: E402
import gen_resc  # noqa: E402
import suite  # noqa: E402
from gs_plan import S, Plan  # noqa: E402
from gs_twin import replay  # noqa: E402
from labkit import Results, completion  # noqa: E402
from labkit.hostjudge import build_producer  # noqa: E402
from suite import judge, not_built  # noqa: E402
from labkit.resc import run_renode  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox  # noqa: E402

FIRMWARE = Path("/workspace/firmware")
SEED_TREE = Path("/workspace/firmware_seed")
OUT = Path("/workspace/output")
WORK = Path("/tmp/gridsync")
RENODE = Path("/opt/renode")
QUICK = ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk", "/opt/zephyr-venv")
BOARD = "stm32f4_disco"
NODES = 3
# Processor seconds of Renode; docs/MEASUREMENTS.md has what the reference needs.
CPU_BUDGET_S = {1: 250.0, 2: 500.0}
WALL_LIMIT_S = {1: 600.0, 2: 1000.0}

HINTS = {
    "acquire": "Print the offset of every sample: does it shrink, stay, or jump about?",
    "accuracy": "A constant error of some us is a term missing from the offset, not a servo problem.",
    "thermal": "The crystal's error changes: does the servo keep learning after the lock?",
    "foreign-messages": "Compare every field that says whose message it is (problem.md, section 4).",
    "honest-quality": "Look at the flag and the error in the same second of the plot.",
    "congestion": "Waiting only adds delay. What do most of the last few exchanges say?",
    "best-master": "The order of the fields matters, and so does the first difference.",
    "holdover": "What does the servo know about the crystal at the moment the master goes silent?",
}


class PlatformError(RuntimeError):
    """The grader's side failed; nothing is said about the firmware."""


def assemble(level: int, work: Path) -> Path:
    """The participant's tree with the given files put back in place."""
    source = FIRMWARE if (FIRMWARE / "CMakeLists.txt").is_file() else SEED_TREE
    app = work / "app"
    shutil.copytree(source, app, symlinks=True, ignore=shutil.ignore_patterns("build", ".git"))
    for part in ("common", f"l{level}"):
        for path in sorted((HARNESS / "given" / part).rglob("*")):
            target = app / path.relative_to(HARNESS / "given" / part)
            if path.is_dir():
                if target.is_symlink() or (target.exists() and not target.is_dir()):
                    target.unlink()
                target.mkdir(exist_ok=True)
            else:
                if target.is_symlink() or target.exists():
                    target.unlink()
                shutil.copyfile(path, target)
    return app


def participant_steps(results: Results, level: int, app: Path, cases: list, run_anyway: bool) -> str:
    """Everything that executes participant code outside Renode. Returns the stage that was red, or ''."""
    given = {p.name for part in ("common", f"l{level}") for p in (HARNESS / "given" / part / "src").glob("*.c")}
    mine = sorted(f"app/src/{p.name}" for p in (app / "src").glob("*.c") if p.name not in given)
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
                box.fetch("build/zephyr/zephyr.elf", WORK / "pmu.elf", magic=b"\x7fELF")
            except FetchError as error:
                ok, text = False, f"the build left no usable ELF: {error}"
        results.check("build", checks.TABLE["build"][3], ok, group="build", detail=text)
        if not ok:
            return "build"
        made = build_producer(box, HARNESS / "native/driver.c", [*mine, "app/src/gridclock.c"],
                              include=["app/include", "app/src"], cflags=("-std=gnu11", "-O1", "-Wall", f"-DGS_LEVEL={level}"))
        verdict = judge(box, cases) if made.ok else not_built(cases, made)
        good = verdict.check(results, "native-tests", checks.TABLE["native-tests"][3], see="Section 6",
                             hint="Each line names a call and what your function returned; tests/run.sh is the fast way to try.")
        (OUT / "host_tests.log").write_text("".join(
            f"{'PASS' if r.ok else 'FAIL'} {r.id}{': ' + r.detail if r.detail else ''}\n" for r in verdict.results), encoding="utf-8")
    return "" if good or run_anyway else "host suite"


def read_nodes(plans: list[Plan]) -> list[checks.Node]:
    nodes = []
    for plan in plans:
        logs = WORK / f"pmu{plan.node + 1}"
        truth, events = ((logs / name).read_text(encoding="ascii").splitlines() for name in ("truth.csv", "events.log"))
        twin = replay(plan, events)
        for name, got, want in (("truth.csv", truth, twin.truth), ("events.log", events, twin.events)):
            if got != want:
                at = next((i for i, pair in enumerate(zip(got, want)) if pair[0] != pair[1]), min(len(got), len(want)))
                raise PlatformError(f"pmu{plan.node + 1}/{name} line {at + 1} differs from the replay of seed {plan.seed}: "
                                    f"{(got[at:at + 1] or ['nothing'])[0][:80]!r} against {(want[at:at + 1] or ['nothing'])[0][:80]!r}")
        nodes.append(checks.Node(plan, truth, events))
    return nodes


def describe(results: Results, nodes: list[checks.Node]) -> None:
    """Windows, plots and numbers of the report."""
    plan = nodes[0].plan
    results.window("crystal warms up", 18, 28, checks=["thermal"])
    for w in plan.wrong:
        results.window(f"wrong messages: {w.kind}", w.start / S, w.end / S, checks=["foreign-messages"])
    if plan.level == 2:
        results.window("messages wait in a switch", 18, 43, checks=["congestion"])
        for w in plan.rogues:
            results.window(f"clock with worse {w.kind}", w.start / S, w.end / S, checks=["best-master"])
        results.window("no master", plan.lost / S, plan.back / S, checks=["holdover"])
        results.window("backup only", plan.back / S, plan.prim / S, checks=["recovery", "best-master"])
    for node in nodes:
        points = [(node.t[i] / S, max(-3.0, min(3.0, node.err[i] / 1000))) for i in range(0, len(node.t), 5)]
        results.series(f"error-{node.name}", f"{node.name}: clock error (cut at 3 us)", points, x_label="true time (s)",
                       y_label="us", bands=[{"y": 1.0, "name": "1 us"}, {"y": -1.0, "name": "-1 us"}])
        results.series(f"quality-{node.name}", f"{node.name}: quality (0 UNSYNC, 1 LOCKED, 2 HOLDOVER)",
                       [(node.t[i] / S, node.quality[i]) for i in range(0, len(node.t), 5)], x_label="true time (s)", step=True)


def emulate(results: Results, level: int, seed: int) -> int | None:
    """Renode, its ending, the replay and the checks. An exit code when the run ends early."""
    plans = [Plan(seed, node, level) for node in range(NODES)]
    script = gen_resc.write_run(plans, WORK / "pmu.elf", HARNESS / "model/GridClock.cs", RENODE, WORK,
                                advance_immediately=os.environ.get("GS_ADVANCE") != "0")
    run = run_renode(script, WORK / "renode.log", timeout_s=WALL_LIMIT_S[level], cpu_budget_s=CPU_BUDGET_S[level])
    for plan in plans:
        name = f"pmu{plan.node + 1}"
        (OUT / name).mkdir(exist_ok=True)
        for log in ("truth.csv", "events.log", "uart.log"):
            if (WORK / name / log).is_file():
                shutil.copyfile(WORK / name / log, OUT / name / log)
        results.log(f"{name}: what your firmware printed", OUT / name / "uart.log")
    shutil.copyfile(WORK / "renode.log", OUT / "renode.log")
    results.log("Renode", OUT / "renode.log", tail_lines=60)
    results.run_info(seed=seed, level=level, virtual_seconds=plans[0].end / S, renode_exit=run["exit_code"],
                     renode_wall_seconds=run["wall_seconds"], renode_cpu_seconds=run["cpu_seconds"])
    print(f"renode: {run}")
    trusted = [completion.TrustedLog(f"GridClock {log} of pmu{plan.node + 1}", WORK / f"pmu{plan.node + 1}" / name,
                                     end=r"END \d+$") for plan in plans for log, name in (("truth log", "truth.csv"), ("event log", "events.log"))]
    # Keep those END entries and add the truth rows' own time (GridClock.cs:172-173, TruthEvery=10):
    # OnTick runs on its own 1 ms LimitTimer (GridClock.cs:28-30), k advances every tick (line 170),
    # and a row is written only when k % 10 == 0 with N(k * tickNs) in ns as its first field; the
    # firmware only writes registers (ReadDoubleWord/WriteDoubleWord), so it can change a row's
    # fields, never add, remove or retime a row. In gs02/ref1a pmu1 truth.csv the last row is
    # 39991519620 ns = 39.99151962 s against planned_seconds 40.02 s: distance 0.02848038 s; the
    # period of the line is ten ticks = 0.01000038 s, two periods 0.02000076 s; within_s 0.0485 s
    # (0.02848038 + 0.02000076 = 0.04848114, rounded up).
    trusted += [completion.TrustedLog(f"GridClock truth rows of pmu{plan.node + 1}", WORK / f"pmu{plan.node + 1}" / "truth.csv",
                                      stamp=r"^(\d+),", within_s=0.0485, unit_s=1e-9) for plan in plans]
    ended = completion.judge(run, trusted).stop(results, checks.table(level), OUT)
    if ended is not None:
        return ended
    nodes = read_nodes(plans)
    describe(results, nodes)
    for found in checks.judge(nodes):
        group, *weights, title = checks.TABLE[found.id]
        results.check(found.id, title, found.ok, group=group, weight=weights[level - 1], detail=found.detail,
                      expected="" if found.ok else found.expected, actual="" if found.ok else found.actual, at=found.at,
                      hint="" if found.ok else HINTS.get(found.id, ""), see="" if found.ok else "Section 6")
        for m in found.margins:
            results.metric(f"{found.id}.{m.quantity}", m.worst, unit=m.unit, group=group,
                           target=f"{'<' if m.sense == 'max' else '>='} {m.limit:g}")
    return None


def main() -> int:
    level = int((HARNESS / "level/LEVEL").read_text())
    results = Results("gridsync", "GridSync: microsecond time for a power grid", variant=f"level-{level}")
    results.baseline(checks.BASELINE)
    if os.environ.get("GS_RUN_ANYWAY") == "1":
        results.run_info(matrix_only=True)
        print("GS_RUN_ANYWAY=1: a red host suite does not end this run. For mutant matrices only.")
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html"):
        (OUT / name).unlink(missing_ok=True)
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(mode=0o700)
    table, run_anyway = checks.table(level), os.environ.get("GS_RUN_ANYWAY") == "1"
    try:
        cases = suite.cases(level, random.SystemRandom())
        app = assemble(level, WORK)
        trusted = Manifest.take([HARNESS, HARNESS.parent / "scripts", *[p for p in ["/opt/labkit"] if Path(p).exists()]],
                                quick=[p for p in QUICK if Path(p).exists()])
        red = participant_steps(results, level, app, cases, run_anyway)
        if not trusted.check(results):
            red = red or "comparison of the trusted files"
        if red:
            return results.stop_after(red, table, OUT)
        results.firmware(WORK / "pmu.elf")
        # Drawn now, when nothing that ran for the participant is alive.
        seed = int(os.environ.get("GS_SEED") or secrets.randbelow(2**31 - 1) + 1)
        print(f"GS_SEED={seed} (replays this run)")
        code = emulate(results, level, seed)
        return results.write(OUT) if code is None else code
    except Exception as error:  # noqa: BLE001 - what participant code does wrong is an Outcome, not an exception
        traceback.print_exc()
        results.infrastructure_error(f"{type(error).__name__}: {error}")
        results.not_judged(table, "not judged: the grader failed")
        return results.write(OUT)


if __name__ == "__main__":
    raise SystemExit(main())
