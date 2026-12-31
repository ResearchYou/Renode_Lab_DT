#!/usr/bin/env python3
"""One graded CargoLog run, in the order of labkit's SANDBOX.md. Exit 0 pass, 1 fail, 3 void.

    python3 -P tools/grade.py          # from the harness: the staged trusted/ or /workspace/harness

The participant's part is exactly four files: src/cl_pure.c, src/cl_flash.c, src/cl_flash.h and
src/cl_ftl.c; the tree that is built is given/ plus these four. Build and host suite run as
another user in a Sandbox; then the trusted files are compared; then the seed is drawn and the plan
written; then Renode flies the ELF against CargoBench.cs; then labkit.completion and checks (through
judge.judge_run) decide.

Environment, set by the staff and never by the participant's files: CL_FIRMWARE (default
/workspace/firmware), CL_OUT (/workspace/output), CL_WORK (/tmp/clgrade), CL_LEVEL or the file
level/LEVEL (default 1), CL_SEED replays a draw, CL_RUN_ANYWAY=1 flies after a red host suite
(mutant matrix only; results.json then says run_anyway: true), CL_WALL_LIMIT_S, CL_CPU_BUDGET_S.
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
# gen_plan.py looks for cargo.py under trusted/model (the staged tree); in an image the model lies
# under the harness itself, so name it.
os.environ.setdefault("CL_HUB", str(HARNESS / "model"))
sys.path[:0] = [str(HARNESS / part) for part in ("tools", "model", "native")] + [os.environ.get("LABKIT_DIR", "/opt/labkit")]

import checks  # noqa: E402
import gen_plan  # noqa: E402
import gen_resc  # noqa: E402
import suite  # noqa: E402
from labkit import Results as LabkitResults, completion  # noqa: E402
from labkit.hostjudge import build_producer, judge, not_built  # noqa: E402
from labkit.resc import end_marker, run_renode  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox  # noqa: E402

cargo = gen_plan.cargo

FIRMWARE = Path(os.environ.get("CL_FIRMWARE", "/workspace/firmware"))
OUT = Path(os.environ.get("CL_OUT", "/workspace/output"))
WORK = Path(os.environ.get("CL_WORK", "/tmp/clgrade"))
LEVEL_FILE = HARNESS / "level" / "LEVEL"
LEVEL = int(os.environ.get("CL_LEVEL") or (LEVEL_FILE.read_text().strip() if LEVEL_FILE.is_file() else "1"))
GIVEN = HARNESS / "given"
QUICK = ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk", "/opt/zephyr-venv")
# Processor budget: at least three times the most cpu_seconds of the level's dearest accepted design,
# up to the next 10 s: the reference at level 1 (22.5 s), a driver that polls with k_busy_wait at
# level 2 (74.2 s); the wall limit is three times the budget. docs/MEASUREMENTS.md has the runs.
CPU_BUDGET_S = {1: 70.0, 2: 230.0}
WALL_LIMIT_S = {1: 210.0, 2: 690.0}
# The virtual length of a normal run of each level (SPEC section 8), used as the planned end only
# when the bench's log has no END line (a cut or stopped run).
NORMAL_S = {1: 1.8, 2: 6.0}


def cpu_budget(level: int) -> float:
    return float(os.environ["CL_CPU_BUDGET_S"]) if os.environ.get("CL_CPU_BUDGET_S") else CPU_BUDGET_S[level]


def wall_limit(level: int) -> float:
    return float(os.environ.get("CL_WALL_LIMIT_S") or WALL_LIMIT_S[level])


SUBMITTED = ("src/cl_pure.c", "src/cl_flash.c", "src/cl_flash.h", "src/cl_ftl.c")
MAX_SOURCE = 256 * 1024
EVIDENCE = ("cargo.log", "plan.txt", "chip.log", "run.resc", "console.log", "renode.log", "image.bin")
BUILD_HINT = ("Only src/cl_pure.c, src/cl_flash.c, src/cl_flash.h and src/cl_ftl.c of your tree are built, "
              "with the harness's own other files.")
HOST_HINT = "Each line names a case and what your function returned."


class Results(LabkitResults):
    """labkit's Results with the scenario's evidence file named in results.json."""

    def to_dict(self) -> dict:
        doc = super().to_dict()
        doc["evidence_files"] = ["cargo.log"]
        return doc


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
    """The content of one of the participant's four files, or a sentence about why it is not built."""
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
    """Files the participant added or changed beside the four: none of them reaches the build."""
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
    """given/ plus the participant's four files; a sentence when one of them cannot be taken."""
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
        build = box.run(["west", "build", "-p", "always", "-b", "stm32f4_disco", "-d", "build", "app",
                         "--", f"-DUSER_CACHE_DIR={box.work}/home/zcache"],
                        limits=Limits(wall_s=600.0))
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
            box, HARNESS / "native/driver.c", ["app/src/cl_pure.c"],
            given=[GIVEN / "include/cl_pure.h"],
            include=["app/include", "app/src"],
            cflags=("-std=gnu11", "-O1", "-Wall"))
        verdict = judge(box, cases) if made.ok else not_built(cases, made)
        good = verdict.check(results, "host-tests", checks.TABLE["host-tests"][2], group="build",
                             weight=checks.TABLE["host-tests"][1], hint=HOST_HINT)
        (OUT / "host_tests.log").write_text("".join(
            f"{'PASS' if r.ok else 'FAIL'} {r.id}{': ' + r.detail if r.detail else ''}\n"
            for r in verdict.results), encoding="utf-8")
    return "" if good or run_anyway else "host suite"


def write_script(elf: Path, plan_path: Path, work: Path, level: int | None = None) -> Path:
    """gen_resc's script, with the bench found under this harness and labkit's end marker."""
    if level is None:
        level = gen_resc.level_of(plan_path)
    text = gen_resc.script(elf=elf, plan=plan_path, out=work, level=level)
    first, rest = text.split("\n", 1)
    if not first.startswith("include @") or not rest.endswith("\nquit\n"):
        raise ValueError("gen_resc's script no longer starts with the include or ends with quit")
    # The run has no fixed length before the flight; the normal length of this level stands in the
    # marker, and labkit.completion takes END's own time when the log has one.
    marker = "".join(line + "\n" for line in end_marker(NORMAL_S[level]))
    path = work / "run.resc"
    path.write_text(f"include @{HARNESS / 'renode/CargoBench.cs'}\n"
                    f"{rest[:-len('quit' + chr(10))]}{marker}quit\n", encoding="utf-8")
    return path


def end_time(path: Path) -> float | None:
    """The virtual time of the complete END line in cargo.log, in seconds; None when there is none."""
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


def emulate(results: Results, seed: int) -> int:
    """Draw the plan, fly Renode, judge its ending and the log; the exit code."""
    plan = cargo.draw(LEVEL, seed)
    plan_path = WORK / "plan.txt"
    plan_path.write_text(gen_plan.text(plan), encoding="ascii")
    gen_resc.write_fills(WORK)
    script = write_script(WORK / "fw.elf", plan_path, WORK, LEVEL)
    ran = run_renode(script, WORK / "renode.log", timeout_s=wall_limit(LEVEL),
                     cpu_budget_s=cpu_budget(LEVEL),
                     args=("--disable-xwt", "--console", "--plain"), hold_stdin=True)
    for name in EVIDENCE:
        if (WORK / name).is_file():
            shutil.copyfile(WORK / name, OUT / name)
    end_s = end_time(WORK / "cargo.log")
    planned_s = end_s if end_s is not None else NORMAL_S[LEVEL]
    results.run_info(seed=seed, virtual_seconds=end_s, renode_exit=ran["exit_code"],
                     renode_wall_seconds=ran["wall_seconds"], renode_cpu_seconds=ran["cpu_seconds"])
    print(f"renode: {ran}")
    renode_log, cargo_log = WORK / "renode.log", WORK / "cargo.log"
    errors = [line for line in (renode_log.read_text(errors="replace").splitlines() if renode_log.is_file() else [])
              if "CARGO BENCH ERROR" in line]
    if errors:
        return void(results, f"the bench failed: {errors[0].strip()[:200]}")
    ended = completion.judge(
        ran,
        [completion.TrustedLog("bench", cargo_log, boot=r"^0 MODEL cargolog 1 ",
                               stamp=r"^(\d+) STAMP$", within_s=0.2, reached=False),
         completion.TrustedLog("bench end", cargo_log, end=r"^\d+ END$", reached=False),
         completion.TrustedLog("bench model", renode_log, end=r".*CARGO_BENCH_END", reached=False)],
        planned_s=planned_s)
    code = ended.stop(results, checks.table(LEVEL), OUT)
    if code is not None:
        return code
    verdict, why = checks.record(results, WORK)
    if verdict == "void":
        return void(results, f"the bench log is void: {why}")
    return results.write(OUT)


def main() -> int:
    results = Results("cargolog", "CargoLog: a flash translation layer that survives the crane",
                      variant=f"level-{LEVEL}")
    run_anyway = os.environ.get("CL_RUN_ANYWAY") == "1"
    if run_anyway:
        results.run_info(run_anyway=True, matrix_only="CL_RUN_ANYWAY=1: a red host suite does not end this run")
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html", "build.log", "host_tests.log", *EVIDENCE):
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
        seed = int(os.environ.get("CL_SEED") or secrets.randbelow(2**31 - 1) + 1)
        print(f"CL_SEED={seed} (replays this run)")
        return emulate(results, seed)
    except Exception as error:  # noqa: BLE001 - platform failure is a void run, not a crash
        traceback.print_exc()
        results.infrastructure_error(f"{type(error).__name__}: {error}")
        results.not_judged(table, "not judged: the grader failed")
        return results.write(OUT)


if __name__ == "__main__":
    raise SystemExit(main())