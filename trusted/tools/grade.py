#!/usr/bin/env python3
"""One graded RailLock run, in the order of labkit's SANDBOX.md. Exit 0 pass, 1 fail, 3 void.

    python3 -P tools/grade.py          # from the harness: the staged trusted/ or /workspace/harness

The participant's part is exactly three files: src/rl_pure.c, src/rl_pure.h and src/raillock.c;
the tree that is built is given/ plus these three. Build and host suite run as another user in a
Sandbox; then the trusted files are compared; then the seed is drawn and the plan written; then
Renode runs the ELF against InterlockingPlant.cs; then labkit.completion and checks decide.

Environment, set by the staff and never by the participant's files: RL_FIRMWARE (default
/workspace/firmware), RL_OUT (/workspace/output), RL_WORK (/tmp/rlgrade), RL_LEVEL or the file
level/LEVEL (default 1), RL_SEED replays a draw, RL_RUN_ANYWAY=1 runs after a red host suite
(mutant matrix only; results.json then says so), RL_WALL_LIMIT_S, RL_CPU_BUDGET_S.
"""

from __future__ import annotations

import os
import random
import re
import secrets
import shutil
import stat
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True  # a __pycache__ in the harness would be a changed trusted file

HARNESS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HARNESS / part) for part in ("tools", "model", "native")] + [os.environ.get("LABKIT_DIR", "/opt/labkit")]

import checks  # noqa: E402
import gen_plan  # noqa: E402
import gen_resc  # noqa: E402
import judge  # noqa: E402
import suite  # noqa: E402
from labkit import Results as LabkitResults, completion  # noqa: E402
from labkit.hostjudge import build_producer, judge as judge_host, not_built  # noqa: E402
from labkit.resc import end_marker, mark_token, paced_run, run_renode  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox  # noqa: E402

yard = gen_plan.yard

FIRMWARE = Path(os.environ.get("RL_FIRMWARE", "/workspace/firmware"))
OUT = Path(os.environ.get("RL_OUT", "/workspace/output"))
WORK = Path(os.environ.get("RL_WORK", "/tmp/rlgrade"))
LEVEL_FILE = HARNESS / "level" / "LEVEL"
LEVEL = int(os.environ.get("RL_LEVEL") or (LEVEL_FILE.read_text().strip() if LEVEL_FILE.is_file() else "1"))
GIVEN = HARNESS / "given"
QUICK = ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk", "/opt/zephyr-venv")

# Processor budget a level: three times the dearest accepted design on its image (rl08a, seeds 1 to 20 of the
# reference and 1 to 3 of the design that looks every 1.5 ms: 45.2 s at level 1, 46.7 s at level 2), up to the next
# 10 s (docs/MEASUREMENTS.md). The wall limit is three times the budget.
CPU_BUDGET_S = {1: 140.0, 2: 150.0}
WALL_LIMIT_S = 900.0        # when RL_LEVEL names no level with a budget
# Pace marks with the processor's busy share: 16 slices of 7.625 s (whole quanta of 100 us) over the 122 s the
# script runs. A right firmware needs 49 to 78 s, so about ten slices of it; the processor halts at END and
# what follows costs nearly nothing. The busy limit is the contract's 0.6 (section 3): the processor sleeps
# between two looks.
MARK_SLICES = 16
BUSY_LIMIT = 0.6
BUSY_MACHINE = ("raillock",)
QUANTUM_S = 100e-6

SUBMITTED = ("src/rl_pure.c", "src/rl_pure.h", "src/raillock.c")
MAX_SOURCE = 256 * 1024
EVIDENCE = ("rail.log", "plan.txt", "run.resc", "console.log", "renode.log", "build.log", "host_tests.log")
BUILD_HINT = ("Only src/rl_pure.c, src/rl_pure.h and src/raillock.c of your tree are built, "
              "with the harness's own other files.")
HOST_HINT = "Each line names a function, its arguments and what it returned."


class Results(LabkitResults):
    """labkit's Results with the scenario's evidence file named in results.json."""

    def to_dict(self) -> dict:
        doc = super().to_dict()
        doc["evidence_files"] = ["rail.log"]
        return doc


def cpu_budget() -> float | None:
    if os.environ.get("RL_CPU_BUDGET_S"):
        return float(os.environ["RL_CPU_BUDGET_S"])
    return CPU_BUDGET_S.get(LEVEL)


def wall_limit() -> float:
    """Three times the processor budget, which leaves a loaded machine room; 900 s without one."""
    if os.environ.get("RL_WALL_LIMIT_S"):
        return float(os.environ["RL_WALL_LIMIT_S"])
    budget = CPU_BUDGET_S.get(LEVEL)
    return 3 * budget if budget else WALL_LIMIT_S


def read_plain(path: Path, limit: int) -> bytes | None:
    """The bytes of a regular file of at most limit bytes that is no link; else None."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    with os.fdopen(fd, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            return None
        data = handle.read(limit + 1)
    return data if len(data) <= limit else None


def submitted(name: str) -> tuple[bytes, str]:
    """The content of one of the participant's three files, or a sentence about why it is not built."""
    at = FIRMWARE
    for part in Path(name).parts[:-1]:
        at = at / part
        if os.path.lexists(at) and not stat.S_ISDIR(os.lstat(at).st_mode):
            return b"", f"{name}: {part} is not a directory of your own (a link or a file)"
    path = FIRMWARE / name
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return b"", f"{name} is missing"
    for test, what in ((stat.S_ISLNK, "a link"), (stat.S_ISDIR, "a directory")):
        if test(info.st_mode):
            return b"", f"{name} is {what}: hand in the file itself"
    if not stat.S_ISREG(info.st_mode):
        return b"", f"{name} is not a regular file"
    if info.st_size > MAX_SOURCE:
        return b"", f"{name} has {info.st_size} bytes, at most {MAX_SOURCE} are built"
    data = read_plain(path, MAX_SOURCE)
    return (b"", f"{name} cannot be read") if data is None else (data, "")


def not_used() -> list[str]:
    """Files the participant added or changed beside the three: none of them reaches the build."""
    found = []
    for folder, dirs, files in os.walk(FIRMWARE):
        top = Path(folder) == FIRMWARE
        dirs[:] = sorted(d for d in dirs if not (top and d in ("build", ".git", "tests")))
        links = [d for d in dirs if (Path(folder) / d).is_symlink()]
        for name in sorted(files) + links:
            path = Path(folder) / name
            rel = path.relative_to(FIRMWARE).as_posix()
            if rel in SUBMITTED:
                continue
            given = GIVEN / rel
            if given.is_file() and read_plain(path, given.stat().st_size) == given.read_bytes():
                continue
            found.append((rel if rel.isprintable() else repr(rel))[:80])
            if len(found) >= 1000:
                return sorted(found)
    return sorted(found)


def unused_line(names: list[str]) -> str:
    if not names:
        return ""
    more = f" and {len(names) - 5} more" if len(names) > 5 else ""
    return f"; not used: {', '.join(names[:5])}{more}"


def assemble(work: Path) -> tuple[Path, str]:
    """given/ plus the participant's three files; a sentence when one of them cannot be taken."""
    if not FIRMWARE.is_dir():
        raise FileNotFoundError(f"no firmware directory at {FIRMWARE}")
    app = work / "app"
    shutil.copytree(GIVEN, app, symlinks=True)
    problems = []
    for name in SUBMITTED:
        data, problem = submitted(name)
        if problem:
            problems.append(problem)
            continue
        (app / name).parent.mkdir(parents=True, exist_ok=True)
        (app / name).write_bytes(data)
    return app, "; ".join(problems)


def add(results: Results, id_: str, ok: bool, detail: str, **more) -> None:
    group, weight, title = checks.TABLE[id_]
    results.check(id_, title, ok, group=group, weight=weight, detail=detail, **more)


def participant_steps(results: Results, app: Path, problem: str, cases: list,
                      run_anyway: bool) -> str:
    """Build and host suite as the participant user; the red stage or ''."""
    unused = unused_line(not_used())
    if problem:
        (OUT / "build.log").write_text(f"error: {problem}\n", encoding="utf-8")
        results.build(False, log_path=OUT / "build.log")
        add(results, "build", False, problem + unused, hint=BUILD_HINT)
        return "build"
    with Sandbox(hide=[HARNESS, WORK], protect=[OUT]) as box:
        print(f"sandbox: participant code runs as uid {box.uid}, own network: {box.network_isolated}")
        box.put(app, "app")
        # Zephyr's cache must lie where the participant user can write, or cmake takes
        # $ZEPHYR_BASE/.cache and the build fails. Named by environment, not by -D: the build takes
        # no argument. The directory must exist (user_cache.cmake tests that it is writable).
        cache = f"{box.work}/home/zcache"
        box.run(["mkdir", "-p", cache])
        build = box.run(["west", "build", "-p", "always", "-b", "stm32f4_disco", "-d", "build", "app"],
                        env={"XDG_CACHE_HOME": cache}, limits=Limits(wall_s=600.0))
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
        add(results, "build", ok, text + unused, hint=BUILD_HINT)
        if not ok:
            return "build"
        made = build_producer(
            box, HARNESS / "native/driver.c", ["app/src/rl_pure.c"],
            given=[GIVEN / "include/rl.h"],
            include=["app/include", "app/src"],
            cflags=("-std=gnu11", "-O1", "-Wall"))
        verdict = judge_host(box, cases) if made.ok else not_built(cases, made)
        good = suite.check(results, verdict, checks.TABLE["host-tests"][2],
                           weight=checks.TABLE["host-tests"][1], hint=HOST_HINT)
        (OUT / "host_tests.log").write_text("".join(
            f"{'PASS' if r.ok else 'FAIL'} {r.id}{': ' + r.detail if r.detail else ''}\n"
            for r in verdict.results), encoding="utf-8")
    return "" if good or run_anyway else "host suite"


def usual_end(plan) -> float:
    """When this draw ends with the host model's reference, in seconds (49 to 78 s, 0.05 s to compute).

    The run has no fixed length: the model writes END and halts the processor. A run that was
    stopped before its END is measured against this time."""
    return int(yard.fly(plan, "reference")[-1].split()[0]) / 1_000_000


def write_script(elf: Path, plan_path: Path, work: Path, usual_s: float) -> Path:
    """gen_resc's script, with the model found under this harness, pace marks and labkit's end marker."""
    rows = gen_resc.script(elf=elf, plan=plan_path, out=work).splitlines()
    if not rows or not rows[0].startswith("include @") or rows[-1] != "quit":
        raise ValueError("gen_resc's script no longer starts with the include or ends with quit")
    run_at = next(i for i, row in enumerate(rows) if row.startswith("emulation RunFor "))
    slices = paced_run(gen_resc.RUN_US / 1e6, marks=MARK_SLICES, quantum_s=QUANTUM_S,
                       token=mark_token(), busy=BUSY_MACHINE)
    rows = rows[:run_at] + slices + rows[run_at + 1:]
    # The marker only proves that the script came to its end; completion.judge is given END's time.
    rows = [f"include @{HARNESS / 'renode/InterlockingPlant.cs'}"] + rows[1:-1] + end_marker(usual_s) + ["quit"]
    path = work / "run.resc"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def end_time(path: Path) -> float | None:
    """The virtual time of the complete END line in rail.log, in seconds; None when there is none."""
    try:
        text = path.read_text(encoding="ascii", errors="replace")
    except OSError:
        return None
    for line in reversed(text.split("\n")[:-1]):  # only lines that ended in a newline
        found = re.fullmatch(r"(\d+) END", line)
        if found:
            return int(found[1]) / 1_000_000
    return None


def void(results: Results, why: str) -> int:
    results.infrastructure_error(why)
    results.not_judged(checks.table(LEVEL), f"not judged: {why}")
    return results.write(OUT)


def largest_share(ran: dict) -> float | None:
    """The busiest slice between two pace marks (the share since the start is diluted by the halt at END)."""
    found = ran.get("slice_busy")
    values = [v for row in found.values() for v in row] if isinstance(found, dict) else []
    return max(values) if values else None


def emulate(results: Results, seed: int) -> int:
    """Draw the plan, run Renode, judge its ending and the log; the exit code."""
    plan = yard.draw(LEVEL, seed)
    plan_path = WORK / "plan.txt"
    plan_path.write_text(gen_plan.text(plan), encoding="ascii")
    usual_s = usual_end(plan)
    script = write_script(WORK / "fw.elf", plan_path, WORK, usual_s)
    ran = run_renode(script, WORK / "renode.log", timeout_s=wall_limit(), cpu_budget_s=cpu_budget(),
                     busy_limit=BUSY_LIMIT, args=("--disable-xwt", "--console", "--plain"), hold_stdin=True)
    for name in EVIDENCE:
        if (WORK / name).is_file():
            shutil.copyfile(WORK / name, OUT / name)
    rail_log, renode_log = WORK / "rail.log", WORK / "renode.log"
    end_s = end_time(rail_log)
    planned_s = end_s if end_s is not None else usual_s
    results.run_info(seed=seed, virtual_seconds=end_s, renode_exit=ran["exit_code"],
                     renode_wall_seconds=ran["wall_seconds"], renode_cpu_seconds=ran["cpu_seconds"],
                     renode_busy_limit=BUSY_LIMIT, renode_busy=ran.get("busy", {}),
                     renode_busy_largest_slice=largest_share(ran))
    print(f"renode: {ran}")
    errors = [line for line in (renode_log.read_text(errors="replace").splitlines() if renode_log.is_file() else [])
              if "RAIL PLANT ERROR" in line]
    if errors:
        return void(results, f"the model failed: {errors[0].strip()[:200]}")
    ended = completion.judge(
        ran,
        [completion.TrustedLog("yard", rail_log, boot=r"^0 MODEL ", stamp=r"^(\d+) STAMP$",
                               within_s=0.2, reached=False),
         completion.TrustedLog("yard end", rail_log, end=r"^\d+ END$", reached=False),
         completion.TrustedLog("yard model", renode_log, end=r".*RAIL_PLANT_END", reached=False)],
        planned_s=planned_s)
    if not ended.complete:
        return ended.stop(results, checks.table(LEVEL), OUT)
    lines = judge.read_log(rail_log)
    found, verdict, why = checks.rows(lines, plan)
    if verdict == "void":
        return void(results, f"the yard log is void: {why}")
    # One row run-completes: the yard's reason (the 120 s cap) wins when it has one.
    capped = next(row for row in found if row["id"] == "run-completes")
    if capped["ok"]:
        ended.stop(results, checks.table(LEVEL), OUT)
    else:
        results.run_info(last_trusted_event_s=ended.reached_s, planned_s=ended.planned_s)
        add(results, "run-completes", False, capped["detail"])
    checks.record(results, lines, plan)
    return results.write(OUT)


def main() -> int:
    results = Results("raillock", "RailLock: the interlocking of a passing loop", variant=f"level-{LEVEL}")
    run_anyway = os.environ.get("RL_RUN_ANYWAY") == "1"
    results.run_info(matrix_only="RL_RUN_ANYWAY=1: a red host suite does not end this run" if run_anyway else "")
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html", *EVIDENCE):
        (OUT / name).unlink(missing_ok=True)
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(mode=0o700)
    table: list = []
    try:
        table = checks.table(LEVEL)
        trusted_paths = [HARNESS] + ([Path("/opt/labkit")] if Path("/opt/labkit").exists() else [])
        trusted = Manifest.take(trusted_paths, quick=[p for p in QUICK if Path(p).exists()])
        app, problem = assemble(WORK)
        cases = suite.cases(random.SystemRandom(), LEVEL)
        red = participant_steps(results, app, problem, cases, run_anyway)
        if not trusted.check(results):
            red = red or "comparison of the trusted files"
        if red:
            return results.stop_after(red, table, OUT)
        results.firmware(WORK / "fw.elf")
        # Drawn now, when nothing that ran for the participant is alive.
        seed = int(os.environ.get("RL_SEED") or secrets.randbelow(2**31 - 1) + 1)
        print(f"RL_SEED={seed} (replays this run)")
        return emulate(results, seed)
    except Exception as error:  # noqa: BLE001 - platform failure is a void run, not a crash
        traceback.print_exc()
        results.infrastructure_error(f"{type(error).__name__}: {error}")
        results.not_judged(table, "not judged: the grader failed")
        return results.write(OUT)


if __name__ == "__main__":
    raise SystemExit(main())
