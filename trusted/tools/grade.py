#!/usr/bin/env python3
"""One graded PartiSafe run, in the order of labkit's SANDBOX.md. Exit 0 pass, 1 fail, 3 void.

    python3 -P tools/grade.py          # from the harness: the staged trusted/ or /workspace/harness

The participant's part is two files, src/ps_pure.c and src/supervisor.c; the tree that is built is
given/ plus these two. Build and host suite run as another user in a Sandbox; then the trusted
files are compared; then the seed is drawn and the plan written; then Renode flies the ELF against
PartiBench.cs; then labkit.completion and judge.judge (through checks) decide.

Environment, set by the staff and never by the participant's files: PS_FIRMWARE (default
/workspace/firmware), PS_OUT (/workspace/output), PS_WORK (/tmp/psgrade), PS_LEVEL or the file
level/LEVEL (default 1), PS_SEED replays a draw, PS_RUN_ANYWAY=1 flies after a red host suite
(mutant matrix only; results.json then says run_anyway: true), PS_WALL_LIMIT_S, PS_CPU_BUDGET_S.
"""

from __future__ import annotations

import json
import os
import random
import secrets
import shutil
import stat
import sys
import traceback
from pathlib import Path

sys.dont_write_bytecode = True  # a __pycache__ in the harness would be a changed trusted file

HARNESS = Path(__file__).resolve().parents[1]
# gen_plan.py looks for parti.py under trusted/model (the staged tree); in an image the model lies
# under the harness itself, so name it.
os.environ.setdefault("PS_HUB", str(HARNESS / "model"))
sys.path[:0] = [str(HARNESS / part) for part in ("tools", "model", "native")] + [os.environ.get("LABKIT_DIR", "/opt/labkit")]

import checks  # noqa: E402
import gen_plan  # noqa: E402
import gen_resc  # noqa: E402
import judge as validator  # noqa: E402
import suite  # noqa: E402
from labkit import Results as LabkitResults, completion  # noqa: E402
from labkit.hostjudge import build_producer, judge, not_built  # noqa: E402
from labkit.resc import end_marker, run_renode  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox  # noqa: E402

parti = gen_plan.parti

FIRMWARE = Path(os.environ.get("PS_FIRMWARE", "/workspace/firmware"))
OUT = Path(os.environ.get("PS_OUT", "/workspace/output"))
WORK = Path(os.environ.get("PS_WORK", "/tmp/psgrade"))
LEVEL_FILE = HARNESS / "level" / "LEVEL"
LEVEL = int(os.environ.get("PS_LEVEL") or (LEVEL_FILE.read_text().strip() if LEVEL_FILE.is_file() else "1"))
GIVEN = HARNESS / "given"
QUICK = ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk", "/opt/zephyr-venv")
# The processor budgets and wall limits (docs/MEASUREMENTS.md, pt02). The dearest accepted design
# on the kit1.9.0 image is the supervisor that polls with k_usleep(100): it needed 12.317 s at
# level 1 and 25.140 s at level 2 over seeds 1..4 (pt02-m1, pt02-m2; the reference needed 10.391
# and 19.184 s). Three times each rounded up to the next 10 s is 40 s and 80 s; the wall limit is
# three times each budget. The environment variables still override both when set.
CPU_BUDGET_S = {1: 40.0, 2: 80.0}
WALL_LIMIT_S = {1: 120.0, 2: 240.0}
# The share of the virtual time the processor may be busy, read at the ten pace marks of gen_resc.py.
BUSY_LIMIT = 0.6


def cpu_budget(level: int) -> float:
    return float(os.environ["PS_CPU_BUDGET_S"]) if os.environ.get("PS_CPU_BUDGET_S") else CPU_BUDGET_S[level]


def wall_limit(level: int) -> float:
    return float(os.environ.get("PS_WALL_LIMIT_S") or WALL_LIMIT_S[level])

SUBMITTED = ("src/ps_pure.c", "src/supervisor.c")
MAX_SOURCE = 256 * 1024
EVIDENCE = ("bench.log", "plan.txt", "syms.json", "run.resc", "console.log", "renode.log")
BUILD_HINT = "Only src/ps_pure.c and src/supervisor.c of your tree are built, with the harness's own other files."
HOST_HINT = "Each line names a case and what your function returned."


class Results(LabkitResults):
    """labkit's Results with the scenario's evidence file named in results.json."""

    def to_dict(self) -> dict:
        doc = super().to_dict()
        doc["evidence_files"] = ["bench.log"]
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
    """The content of one of the participant's two files, or a sentence about why it is not built."""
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
    """Files the participant added or changed beside the two: none of them reaches the build."""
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
    """given/ plus the participant's two files; a sentence when one of them cannot be taken."""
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


def memory_map(elf: Path, offsets_h: Path) -> dict:
    """The addresses of the built ELF. A gen_resc.MapError is not caught here: the run is void.

    No participant's file has caused one: the linker script takes .noinit.* and .user_stacks* in
    the order of the objects, unsorted, and ps_glue.c's come before supervisor.c's (run pb04-a, P9
    and four rows with objects in the harness's section names).
    """
    return gen_resc.addresses(gen_resc.elf_symbols(elf), gen_resc.current_offset(offsets_h))


def participant_steps(results: Results, app: Path, problem: str, cases: list,
                      run_anyway: bool) -> tuple[str, dict]:
    """Build and host suite as the participant user. (The red stage or '', the addresses)."""
    unused = unused_line(not_used())
    if problem:
        (OUT / "build.log").write_text(f"error: {problem}\n", encoding="utf-8")
        results.build(False, log_path=OUT / "build.log")
        add(results, "build", False, problem + unused, hint=BUILD_HINT)
        return "build", {}
    syms: dict = {}
    with Sandbox(hide=[HARNESS, WORK], protect=[OUT]) as box:
        print(f"sandbox: participant code runs as uid {box.uid}, own network: {box.network_isolated}")
        box.put(app, "app")
        build = box.run(["west", "build", "-p", "always", "-b", "stm32f4_disco", "-d", "build", "app", "--",
                         f"-DEXTRA_CFLAGS=-DPS_LEVEL={LEVEL}", f"-DUSER_CACHE_DIR={box.work}/home/zcache"],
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
                box.fetch("build/zephyr/include/generated/zephyr/offsets.h", WORK / "offsets.h")
                syms = memory_map(WORK / "fw.elf", WORK / "offsets.h")
            except FetchError as error:
                ok, text = False, f"the build left no usable ELF: {error}"
        add(results, "build", ok, text + unused, hint=BUILD_HINT)
        if not ok:
            return "build", {}
        made = build_producer(
            box, HARNESS / "native/driver.c", ["app/src/ps_pure.c"],
            given=[GIVEN / "include/ps_pure.h"],
            include=["app/include", "app/src"],
            cflags=("-std=gnu11", "-O1", "-Wall", f"-DPS_LEVEL={LEVEL}"))
        verdict = judge(box, cases) if made.ok else not_built(cases, made)
        good = verdict.check(results, "host-tests", checks.TABLE["host-tests"][2], group="build",
                             weight=checks.TABLE["host-tests"][1], hint=HOST_HINT)
        (OUT / "host_tests.log").write_text("".join(
            f"{'PASS' if r.ok else 'FAIL'} {r.id}{': ' + r.detail if r.detail else ''}\n"
            for r in verdict.results), encoding="utf-8")
    return "" if good or run_anyway else "host suite", syms


def write_script(elf: Path, plan_path: Path, work: Path, syms: dict) -> Path:
    """gen_resc's script, with the bench found under this harness and labkit's end marker."""
    text = gen_resc.script(elf=elf, plan=plan_path, out=work, syms=syms, watch=True)
    first, rest = text.split("\n", 1)
    if not first.startswith("include @") or not rest.endswith("\nquit\n"):
        raise ValueError("gen_resc's script no longer starts with the include or ends with quit")
    planned_s = (gen_resc.end_us(plan_path) + 1_000) / 1_000_000
    marker = "".join(line + "\n" for line in end_marker(planned_s))
    path = work / "run.resc"
    path.write_text(f"include @{HARNESS / 'renode/PartiBench.cs'}\n"
                    f"{rest[:-len('quit' + chr(10))]}{marker}quit\n", encoding="utf-8")
    return path


def void(results: Results, why: str) -> int:
    results.infrastructure_error(why)
    results.not_judged(checks.table(LEVEL), f"not judged: {why}")
    return results.write(OUT)


def emulate(results: Results, seed: int, syms: dict) -> int:
    """Draw the plan, fly Renode, judge its ending and the log; the exit code."""
    plan = parti.draw(LEVEL, seed)
    plan_path = WORK / "plan.txt"
    plan_path.write_text(gen_plan.model_text(plan), encoding="ascii")
    (WORK / "syms.json").write_text(json.dumps(syms, sort_keys=True) + "\n", encoding="ascii")
    script = write_script(WORK / "fw.elf", plan_path, WORK, syms)
    ran = run_renode(script, WORK / "renode.log", timeout_s=wall_limit(LEVEL),
                     cpu_budget_s=cpu_budget(LEVEL), busy_limit=BUSY_LIMIT,
                     args=("--disable-xwt", "--console", "--plain"), hold_stdin=True)
    for name in EVIDENCE:
        if (WORK / name).is_file():
            shutil.copyfile(WORK / name, OUT / name)
    results.run_info(seed=seed, virtual_seconds=plan.end / 1_000_000, renode_exit=ran["exit_code"],
                     renode_wall_seconds=ran["wall_seconds"], renode_cpu_seconds=ran["cpu_seconds"],
                     renode_busy=ran.get("busy", {}), renode_busy_last=ran.get("busy_last", {}),
                     renode_busy_limit=BUSY_LIMIT)
    print(f"renode: {ran}")
    renode_log, bench_log = WORK / "renode.log", WORK / "bench.log"
    errors = [line for line in (renode_log.read_text(errors="replace").splitlines() if renode_log.is_file() else [])
              if "PARTI BENCH ERROR" in line]
    if errors:
        return void(results, f"the bench failed: {errors[0].strip()[:200]}")
    ended = completion.judge(
        ran,
        [completion.TrustedLog("bench", bench_log, boot=r"^0 MODEL partisafe 1 ",
                               stamp=r"^(\d+) STAMP$", within_s=0.2, reached=False),
         completion.TrustedLog("bench end", bench_log, end=r"^\d+ END$", reached=False),
         completion.TrustedLog("bench model", renode_log, end=r".*PARTI_BENCH_FINISHED", reached=False)],
        planned_s=plan.end / 1_000_000)
    code = ended.stop(results, checks.table(LEVEL), OUT)
    if code is not None:
        return code
    verdict, why = checks.record(results, validator.read_log(bench_log), plan, syms)
    if verdict == "void":
        return void(results, f"the bench log is void: {why}")
    return results.write(OUT)


def main() -> int:
    results = Results("partisafe", "PartiSafe: a wall around a third party's plugin", variant=f"level-{LEVEL}")
    run_anyway = os.environ.get("PS_RUN_ANYWAY") == "1"
    if run_anyway:
        results.run_info(run_anyway=True, matrix_only="PS_RUN_ANYWAY=1: a red host suite does not end this run")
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
        red, syms = participant_steps(results, app, problem, cases, run_anyway)
        if not trusted.check(results):
            red = red or "comparison of the trusted files"
        if red:
            return results.stop_after(red, table, OUT)
        results.firmware(WORK / "fw.elf")
        # Drawn now, when nothing that ran for the participant is alive.
        seed = int(os.environ.get("PS_SEED") or secrets.randbelow(2**31 - 1) + 1)
        print(f"PS_SEED={seed} (replays this run)")
        return emulate(results, seed, syms)
    except Exception as error:  # noqa: BLE001 - platform failure is a void run, not a crash
        traceback.print_exc()
        results.infrastructure_error(f"{type(error).__name__}: {error}")
        results.not_judged(table, "not judged: the grader failed")
        return results.write(OUT)


if __name__ == "__main__":
    raise SystemExit(main())
