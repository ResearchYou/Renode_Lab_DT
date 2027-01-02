#!/usr/bin/env python3
"""One graded HelioCharge evaluation, in the order of labkit's SANDBOX.md. Exit 0 pass, 1 fail, 3 void.

    python3 -P trusted/tools/grade.py     # from the staged tree, or /workspace/harness/tools in an image

The participant's part is exactly three files: src/hc_pure.c, src/hc_pure.h and src/heliocharge.c;
the tree that is built is given/ plus these three. Build and host suite run as another user in a
Sandbox; then the trusted files are compared; then the seed is drawn and the two plans written; then
Renode flies the same ELF twice (level 1: panels A and B, level 2: S and L), labkit.completion judges
each flight and checks.record judges both logs.

Environment, set by the staff and never by the participant's files: HC_FIRMWARE (default
/workspace/firmware), HC_OUT (/workspace/output), HC_WORK (/tmp/hcgrade), HC_LEVEL or the file
level/LEVEL (default 1), HC_SEED replays a draw, HC_RUN_ANYWAY=1 runs after a red host suite
(mutant matrix only; results.json then says so), HC_WALL_LIMIT_S and HC_CPU_BUDGET_S (each flight).
"""

from __future__ import annotations

import gzip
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
sys.path[:0] = [str(HARNESS / part) for part in ("tools", "model", "native")] + [
    os.environ.get("LABKIT_DIR", "/opt/labkit")]

import checks  # noqa: E402
import gen_plan  # noqa: E402
import gen_resc  # noqa: E402
import suite  # noqa: E402
from labkit import Results as LabkitResults, completion  # noqa: E402
from labkit.hostjudge import build_producer, judge as judge_host, not_built  # noqa: E402
from labkit.resc import run_renode  # noqa: E402
from labkit.results import build_errors  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox  # noqa: E402

FIRMWARE = Path(os.environ.get("HC_FIRMWARE", "/workspace/firmware"))
OUT = Path(os.environ.get("HC_OUT", "/workspace/output"))
WORK = Path(os.environ.get("HC_WORK", "/tmp/hcgrade"))
LEVEL_FILE = HARNESS / "level" / "LEVEL"
LEVEL = int(os.environ.get("HC_LEVEL") or (LEVEL_FILE.read_text().strip() if LEVEL_FILE.is_file() else "1"))
GIVEN = HARNESS / "given"
QUICK = ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk", "/opt/zephyr-venv")

# Each flight's limits. The budget is three times the dearest right design flown (docs/TRUSTED.md).
CPU_BUDGET_S = 200.0
WALL_LIMIT_S = 600.0
PLANNED_S = gen_resc.RUN_US / 1_000_000
BOARD = "stm32f4_disco"

SUBMITTED = ("src/hc_pure.c", "src/hc_pure.h", "src/heliocharge.c")
MAX_SOURCE = 256 * 1024
COMPRESS_ABOVE = 5_000_000   # bytes: a larger evidence file is kept compressed
PANELS = {1: ("A", "B"), 2: ("S", "L")}
BUILD_HINT = ("Only src/hc_pure.c, src/hc_pure.h and src/heliocharge.c of your tree are built, "
              "with the harness's own other files.")
HOST_HINT = "Each line names a function, its arguments and what it returned."
# Zephyr's fault handler, printed with logging off; a note for the reader, never a verdict
FATAL_MARKS = (b"Faulting instruction address", b"ZEPHYR FATAL ERROR")


class Results(LabkitResults):
    """labkit's Results with the scenario's evidence files named in results.json."""

    evidence_files: list[str] = []

    def to_dict(self) -> dict:
        doc = super().to_dict()
        doc["evidence_files"] = list(self.evidence_files)
        return doc


def cpu_budget() -> float:
    return float(os.environ["HC_CPU_BUDGET_S"]) if os.environ.get("HC_CPU_BUDGET_S") else CPU_BUDGET_S


def wall_limit() -> float:
    return float(os.environ["HC_WALL_LIMIT_S"]) if os.environ.get("HC_WALL_LIMIT_S") else WALL_LIMIT_S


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
        build = box.run(["west", "build", "-p", "always", "-b", BOARD, "-d", "build", "app"],
                        env={"XDG_CACHE_HOME": cache}, limits=Limits(wall_s=600.0))
        (OUT / "build.log").write_bytes(build.output)
        results.build(build.ok, seconds=build.seconds, log_path=OUT / "build.log")
        ok = build.ok
        text = "the firmware built" if ok else build_errors(build.text) or build.why()
        if ok:
            try:
                box.fetch("build/zephyr/zephyr.elf", WORK / "fw.elf", magic=b"\x7fELF")
            except FetchError as error:
                ok, text = False, f"the build left no usable ELF: {error}"
        add(results, "build", ok, text + unused, hint=BUILD_HINT)
        if not ok:
            return "build"
        made = build_producer(
            box, HARNESS / "native/driver.c", ["app/src/hc_pure.c"],
            given=[GIVEN / "include/hc.h"],
            include=["app/include", "app/src"],
            cflags=("-std=gnu11", "-O1", "-Wall"))
        verdict = judge_host(box, cases) if made.ok else not_built(cases, made)
        good = suite.check(results, verdict, cases, checks.TABLE["host-tests"][2],
                           weight=checks.TABLE["host-tests"][1], hint=HOST_HINT)
        report = "".join(f"{'PASS' if r.ok else 'FAIL'} {r.id}{': ' + r.detail if r.detail else ''}\n"
                         for r in verdict.results)
        (OUT / "host_tests.log").write_text(report, encoding="utf-8")
        print("\n".join(suite.lines(verdict, cases)))
    return "" if good or run_anyway else "host suite"


def write_plans(seed: int) -> list[tuple[str, str, Path]]:
    """Both flights of one draw: (panel, plan text, plan path), each in its own work directory."""
    plan = gen_plan.solar.draw(LEVEL, seed)
    flights = []
    for panel in [run.panel for run in plan["runs"]]:
        folder = WORK / panel
        folder.mkdir()
        text = gen_plan.text(plan, seed, 1, panel)
        path = folder / "plan.txt"
        path.write_text(text, encoding="ascii")
        flights.append((panel, text, path))
    return flights


def largest_share(ran: dict) -> float | None:
    """The busiest slice between two pace marks."""
    found = ran.get("slice_busy")
    values = [v for row in found.values() for v in row] if isinstance(found, dict) else []
    return max(values) if values else None


def keep(source: Path, name: str) -> str:
    """Copy an evidence file to OUT, compressed above COMPRESS_ABOVE; the name it has there."""
    if not source.is_file():
        return ""
    size = source.stat().st_size
    if size > COMPRESS_ABOVE:
        with source.open("rb") as read, gzip.open(OUT / f"{name}.gz", "wb") as write:
            shutil.copyfileobj(read, write)
        name += ".gz"
    else:
        shutil.copyfile(source, OUT / name)
    print(f"evidence: {name}: {size} bytes")
    return name


def dropped_lines(log: Path) -> int:
    """The OUT lines the plant counted without writing (its last lines say how many)."""
    try:
        with log.open("rb") as handle:
            handle.seek(max(0, log.stat().st_size - 65536))
            tail = handle.read()
    except OSError:
        return 0
    found = re.findall(rb"^OUTDROPPED (\d+)$", tail, re.M)
    return int(found[-1]) if found else 0


def fatal_error(console: Path) -> bool:
    """Zephyr's fault handler printed: the firmware stopped there (a note, never a verdict)."""
    try:
        with console.open("rb") as handle:
            previous = b""
            while block := handle.read(1 << 20):
                if any(mark in previous + block for mark in FATAL_MARKS):
                    return True
                previous = block[-64:]
    except OSError:
        pass
    return False


def fly(panel: str, plan_path: Path) -> dict:
    """One Renode process: run_renode's answer, with the evidence copied to OUT."""
    folder = WORK / panel
    gen_resc.main(["--elf", str(WORK / "fw.elf"), "--plan", str(plan_path), "--out", str(folder)])
    wall, budget = wall_limit(), cpu_budget()
    # labkit wants the budget below the wall limit; a wall limit set below it leaves the wall limit alone
    ran = run_renode(folder / "run.resc", folder / "renode.log", timeout_s=wall,
                     cpu_budget_s=budget if budget < wall else None, args=("--disable-xwt", "--console", "--plain"), hold_stdin=True)
    return ran


def judge_ending(ran: dict, folder: Path) -> completion.Completion:
    solar, renode_log = folder / "solar.log", folder / "renode.log"
    return completion.judge(
        ran,
        [completion.TrustedLog("plant", solar, boot=r"MODEL \d", stamp=r"STAMP (\d+)$", unit_s=1e-3,
                               within_s=0.2),
         completion.TrustedLog("plant's end", solar, end=r"END \d+$"),
         completion.TrustedLog("script's end", renode_log, end=r".*LABKIT-END [0-9a-f]{16} t=",
                               reached=False)],
        planned_s=PLANNED_S, participants=gen_resc.MACHINE)


def void(results: Results, why: str) -> int:
    results.infrastructure_error(why)
    results.not_judged(checks.table(LEVEL), f"not judged: {why}")
    return results.write(OUT)


def emulate(results: Results, seed: int) -> int:
    """Draw the two plans, fly them with one ELF, judge the endings and the logs; the exit code."""
    flights = write_plans(seed)
    results.evidence_files = []
    flown: dict[str, dict] = {}
    texts: list[str] = []
    notes: list[str] = []
    ending = None
    for number, (panel, _text, plan_path) in enumerate(flights, 1):
        folder = WORK / panel
        which = f"run {panel} (flight {number} of {len(flights)})"
        ran = fly(panel, plan_path)
        solar = folder / "solar.log"
        name = keep(solar, f"solar_{panel}.log")
        if name:
            results.evidence_files.append(name)
        for source, target in (("console.log", f"console_{panel}.log"), ("plan.txt", f"plan_{panel}.txt"),
                               ("run.resc", f"run_{panel}.resc"), ("renode.log", f"renode_{panel}.log")):
            keep(folder / source, target)
        print(f"renode {which}: {ran}")
        ending = judge_ending(ran, folder)
        dropped = dropped_lines(solar)
        flown[panel] = {
            "renode_exit": ran["exit_code"], "wall_seconds": ran["wall_seconds"],
            "cpu_seconds": ran["cpu_seconds"], "cpu_budget_seconds": ran.get("cpu_budget_seconds"),
            "slice_cpu": ran.get("slice_cpu"), "slice_busy": ran.get("slice_busy"),
            "busy_largest_slice": largest_share(ran), "open_cpu": ran.get("open_cpu"),
            "reached_s": ending.reached_s, "end_ms": end_ms(solar), "pin_changes_dropped": dropped}
        results.run_info(seed=seed, planned_s=PLANNED_S, flights=flown)
        if not ending.complete:
            ending.text = f"{which} ended early: {ending.text}"
            if ending.cause == "firmware" and fatal_error(folder / "console.log"):
                ending.text += " The console shows a Zephyr fault."
            return ending.stop(results, checks.table(LEVEL), OUT)
        # completion.judge was asked first: this is a finished run whose record the firmware flooded.
        if dropped:
            results.run_info(ended_early_by="firmware", last_trusted_event_s=ending.reached_s)
            add(results, "run-completes", False,
                f"{which}: the firmware changed the enable pin, or switched the duty between zero and not "
                f"zero, {dropped + 100000} times; the plant records at most 100000 changes (an accepted "
                "design makes a few dozen), so the run cannot be judged further")
            return results.stop_after(completion.BECAUSE, checks.table(LEVEL), OUT)
        if fatal_error(folder / "console.log"):
            notes.append(f"{which}: the console shows a Zephyr fault, the firmware stopped there and "
                         "the outputs stayed as they were")
        texts.append(solar.read_text(encoding="ascii", errors="replace"))
    plan = gen_plan.parse(flights[0][1])
    found, verdict, why = checks.rows(texts, plan)
    if verdict == "void":
        return void(results, f"a solar log is void: {why}")
    capped = next(row for row in found if row["id"] == "run-completes")
    if capped["ok"]:
        ending.text = "; ".join([f"both runs reached {PLANNED_S:g} s with the model's lines"] + notes)
        ending.stop(results, checks.table(LEVEL), OUT)
    else:
        results.run_info(last_trusted_event_s=ending.reached_s, planned_s=ending.planned_s)
        add(results, "run-completes", False, capped["detail"])
    checks.record(results, texts, plan)
    return results.write(OUT)


def end_ms(log: Path) -> int | None:
    """The model's END line, in milliseconds; None when there is none."""
    try:
        with log.open("rb") as handle:
            handle.seek(max(0, log.stat().st_size - 4096))
            tail = handle.read()
    except OSError:
        return None
    found = re.findall(rb"^END (\d+)\n", tail, re.M)
    return int(found[-1]) if found else None


def main() -> int:
    results = Results("heliocharge", "HelioCharge: the charge controller of a mountain weather station",
                      variant=f"level-{LEVEL}")
    run_anyway = os.environ.get("HC_RUN_ANYWAY") == "1"
    results.run_info(matrix_only="HC_RUN_ANYWAY=1: a red host suite does not end this run" if run_anyway else "")
    OUT.mkdir(parents=True, exist_ok=True)
    stale = ["results.json", "report.html", "build.log", "host_tests.log"]
    stale += [f"{kind}_{panel}.{ext}{tail}" for panel in "ABSL" for kind, ext in
              (("solar", "log"), ("console", "log"), ("plan", "txt"), ("run", "resc"), ("renode", "log"))
              for tail in ("", ".gz")]
    for name in stale:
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
        seed = int(os.environ.get("HC_SEED") or secrets.randbelow(2**31 - 1) + 1)
        print(f"HC_SEED={seed} (replays this run)")
        return emulate(results, seed)
    except Exception as error:  # noqa: BLE001 - platform failure is a void run, not a crash
        traceback.print_exc()
        results.infrastructure_error(f"{type(error).__name__}: {error}")
        results.not_judged(table, "not judged: the grader failed")
        return results.write(OUT)


if __name__ == "__main__":
    raise SystemExit(main())
