#!/usr/bin/env python3
"""One graded StreamGate run, in the order of labkit's SANDBOX.md. Exit 0 pass, 1 fail, 3 void.

    python3 -P trusted/tools/grade.py     # from the staged tree, or /workspace/harness/tools in an image

The participant's part is exactly three files: src/sg_pure.c, src/sg_pure.h and src/server.c;
the tree that is built is given/ plus these three. Build and host suite run as another user in a
Sandbox; then the trusted files are compared; then the seed is drawn and the plan written; then
Renode runs S (the participant's ELF) and P (the trusted bench ELF) on one switch; then
labkit.completion and checks decide.

Environment, set by the staff and never by the participant's files: SG_FIRMWARE (default
/workspace/firmware), SG_OUT (/workspace/output), SG_WORK (/tmp/sggrade), SG_LEVEL or the file
level/LEVEL (default 1), SG_SEED replays a draw, SG_RUN_ANYWAY=1 runs after a red host suite
(mutant matrix only; results.json then says so), SG_WALL_LIMIT_S, SG_CPU_BUDGET_S, SG_BENCH_ELF
(the trusted board P ELF, built once in a pod or held in the image, readable by root alone).
For now the wall limit is 600 s and there is no processor budget unless SG_CPU_BUDGET_S is set;
step 4 measures both.
"""

from __future__ import annotations

import gzip
import os
import random
import re
import secrets
import shutil
import stat
import subprocess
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
import judge  # noqa: E402
import suite  # noqa: E402
from labkit import Results as LabkitResults, completion  # noqa: E402
from labkit.hostjudge import build_producer, judge as judge_host, not_built  # noqa: E402
from labkit.resc import run_renode  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox  # noqa: E402

FIRMWARE = Path(os.environ.get("SG_FIRMWARE", "/workspace/firmware"))
OUT = Path(os.environ.get("SG_OUT", "/workspace/output"))
WORK = Path(os.environ.get("SG_WORK", "/tmp/sggrade"))
LEVEL_FILE = HARNESS / "level" / "LEVEL"
LEVEL = int(os.environ.get("SG_LEVEL") or (LEVEL_FILE.read_text().strip() if LEVEL_FILE.is_file() else "1"))
GIVEN = HARNESS / "given"
QUICK = ("/opt/renode", "/opt/zephyrproject", "/opt/zephyr-sdk", "/opt/zephyr-venv")

WALL_LIMIT_S = 600.0        # step 4 measures wall and processor budgets; no budget unless SG_CPU_BUDGET_S
BUSY_LIMIT = 0.6            # contract section 3: the processor sleeps between two looks
MARK_SLICES = gen_resc.MARK_SLICES
QUANTUM_S = gen_resc.QUANTUM_S
BUSY_MACHINE = gen_resc.BUSY_MACHINE
TAIL_US = gen_resc.TAIL_US

SUBMITTED = ("src/sg_pure.c", "src/sg_pure.h", "src/server.c")
MAX_SOURCE = 256 * 1024
EVIDENCE = ("frames.txt", "frames.txt.gz", "p.log", "s.log", "plan.txt", "run.resc",
            "renode.log", "build.log", "host_tests.log")
CAPTURE_LIMIT = 5_000_000   # bytes: a larger capture is kept compressed as frames.txt.gz
FLOOD_WINDOW_US = 100_000
FLOOD_LIMIT = 1000          # frames from s in any 100 ms; measured accepted maximum is 83
FLOOD_VOID = 200            # from here on a void log of board P is laid to s's frames
BUILD_HINT = ("Only src/sg_pure.c, src/sg_pure.h and src/server.c of your tree are built, "
              "with the harness's own other files.")
HOST_HINT = "Each line names a function, its arguments and what it returned."
WOL = re.compile(r"The packet of type WakeOnLanPacket must have at least \d+ bytes, (\d+) bytes were provided")
PACKET_CONSTRAINT = re.compile(r"PacketConstraintException[^\n]*")


class Results(LabkitResults):
    """labkit's Results with the scenario's evidence files named in results.json."""

    def to_dict(self) -> dict:
        doc = super().to_dict()
        doc["evidence_files"] = ["frames.txt", "p.log"]
        return doc


def cpu_budget() -> float | None:
    return float(os.environ["SG_CPU_BUDGET_S"]) if os.environ.get("SG_CPU_BUDGET_S") else None


def wall_limit() -> float:
    """600 s for now; step 4 sets this from the measured cost."""
    if os.environ.get("SG_WALL_LIMIT_S"):
        return float(os.environ["SG_WALL_LIMIT_S"])
    return WALL_LIMIT_S


def bench_elf() -> Path:
    """Board P's trusted ELF: SG_BENCH_ELF, or one prebuilt in the harness, or built here as root."""
    given = os.environ.get("SG_BENCH_ELF")
    if given:
        path = Path(given)
        if not path.is_file():
            raise FileNotFoundError(f"SG_BENCH_ELF names no file: {path}")
        return path
    prebuilt = HARNESS / "bench.elf"
    if prebuilt.is_file():
        return prebuilt
    source = HARNESS / "bench"
    if not (source / "CMakeLists.txt").is_file():
        raise FileNotFoundError(f"no SG_BENCH_ELF and no bench source at {source}")
    cache = WORK / "zcache_root"
    cache.mkdir(parents=True, exist_ok=True)
    build_dir = WORK / "bench_build"
    done = subprocess.run(
        ["west", "build", "-p", "always", "-b", "stm32f746g_disco", "-d", str(build_dir), str(source)],
        env={**os.environ, "XDG_CACHE_HOME": str(cache)}, capture_output=True, timeout=600)
    if done.returncode != 0:
        tail = done.stdout.decode("utf-8", errors="replace").splitlines()[-20:]
        raise RuntimeError("the trusted bench did not build: " + "; ".join(tail))
    elf = build_dir / "zephyr" / "zephyr.elf"
    if not elf.is_file():
        raise RuntimeError("the trusted bench left no ELF")
    return elf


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
    pure = app / "src" / "sg_pure.c"
    if pure.is_file():
        shutil.copyfile(pure, app / "src" / "design.c")  # the host driver includes design.c
    with Sandbox(hide=[HARNESS, WORK], protect=[OUT]) as box:
        print(f"sandbox: participant code runs as uid {box.uid}, own network: {box.network_isolated}")
        box.put(app, "app")
        # Zephyr's cache must lie where the participant user can write, or cmake takes
        # $ZEPHYR_BASE/.cache and the build fails. Named by environment, not by -D: the build takes
        # no argument. The directory must exist (user_cache.cmake tests that it is writable).
        cache = f"{box.work}/home/zcache"
        box.run(["mkdir", "-p", cache])
        build = box.run(["west", "build", "-p", "always", "-b", "stm32f746g_disco", "-d", "build", "app"],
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
            box, HARNESS / "native/driver.c", [],
            given=[GIVEN / "include/sg.h"],
            include=["app/include", "app/src"],
            cflags=("-std=gnu11", "-O1", "-Wall"))
        verdict = judge_host(box, cases) if made.ok else not_built(cases, made)
        good = suite.check(results, verdict, checks.TABLE["host-tests"][2],
                           weight=checks.TABLE["host-tests"][1], hint=HOST_HINT)
        (OUT / "host_tests.log").write_text("".join(
            f"{'PASS' if r.ok else 'FAIL'} {r.id}{': ' + r.detail if r.detail else ''}\n"
            for r in verdict.results), encoding="utf-8")
    return "" if good or run_anyway else "host suite"


def planned_seconds(plan) -> float:
    """The run's length: the plan's end plus the tail after it, in seconds from the plan's zero."""
    return (plan.end_us + TAIL_US) / 1_000_000


def write_script(elf: Path, plan_path: Path, work: Path, bench: Path) -> Path:
    """gen_resc's paced script (ten slices, marks counting s, end marker), written in work."""
    text = gen_resc.script(s_elf=elf, p_elf=bench, plan=plan_path, out=work)
    rows = text.splitlines()
    if len(rows) < 3 or rows[0] != 'mach create "s"' or rows[-1] != "quit":
        raise ValueError("gen_resc's script no longer starts with s's machine or ends with quit")
    path = work / "run.resc"
    path.write_text(text, encoding="utf-8")
    return path


def end_time(path: Path) -> float | None:
    """The virtual time of the complete END line in frames.txt, in seconds; None when there is none."""
    try:
        text = path.read_text(encoding="ascii", errors="replace")
    except OSError:
        return None
    for line in reversed(text.split("\n")[:-1]):  # only lines that ended in a newline
        found = re.fullmatch(r"END (\d+)", line)
        if found:
            return int(found[1]) / 1_000_000
    return None


def wake_on_lan(renode_log: Path) -> str:
    """A sentence when Renode ended on a packet constraint of a frame the board sent, else ''."""
    try:
        text = renode_log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    found = WOL.search(text)
    if found:
        n = int(found[1])
        return (f"the board sent a {n}-byte UDP datagram to port 9; Renode parses port 9 as Wake-on-LAN, "
                f"which needs at least 102 bytes, and ended the run (PacketConstraintException: the packet "
                f"of type WakeOnLanPacket must have at least 102 bytes, {n} bytes were provided)")
    found = PACKET_CONSTRAINT.search(text)
    if found:
        return f"a frame the board sent ended Renode: {found[0].strip()[:200]}"
    return ""


def s_burst(frame_lines, window_us: int = FLOOD_WINDOW_US) -> tuple[int, int, int]:
    """(count, first_us, last_us) of the most frames from s in any window_us."""
    times = []
    for line in frame_lines:
        w = line.split()
        if not line.endswith("\n") or len(w) < 4 or w[0] in ("STAMP", "END") or w[1] != "s":
            continue
        try:
            times.append(int(w[0]))
        except ValueError:
            continue
    times.sort()
    best, first, last, j = 0, 0, 0, 0
    for i, t in enumerate(times):
        while t - times[j] > window_us:
            j += 1
        if i - j + 1 > best:
            best, first, last = i - j + 1, times[j], t
    return best, first, last


def flood_sentence(frame_lines) -> str:
    count, first, last = s_burst(frame_lines)
    if count <= FLOOD_LIMIT:
        return ""
    return (f"your board sent {count} frames in 100 ms, the limit is {FLOOD_LIMIT} "
            f"(between {first / 1e6:.3f} and {last / 1e6:.3f} s)")


def own_void(frame_lines, why: str) -> str:
    """A sentence when the logs are void through what s did or left undone, else ''.

    Board P starts its plan at T0 and waits for nobody: a board that answers no ARP request until
    then makes P's first datagrams and connects late or lost. And a board that sends several times
    what any accepted design sends, but less than the flood limit, can still make P fall behind."""
    try:
        frames, _stamps, _end = judge.read_capture(frame_lines)
    except (judge.Void, ValueError, IndexError):
        return ""
    first = judge.s_first_answer(frames)
    if first is None or first > gen_plan.T0_US:
        when = "never answered" if first is None else f"first answered at {first / 1e6:.3f} s"
        return (f"your board {when} on the network; the other board starts at {gen_plan.T0_US / 1e6:.3f} s "
                f"and waits for nobody ({why})")
    count, start, last = s_burst(frame_lines)
    if count > FLOOD_VOID:
        return (f"your board sent {count} frames in 100 ms (between {start / 1e6:.3f} and {last / 1e6:.3f} s) "
                f"and the other board could not keep up ({why})")
    return ""


def void(results: Results, why: str) -> int:
    results.infrastructure_error(why)
    results.not_judged(checks.table(LEVEL), f"not judged: {why}")
    return results.write(OUT)


def largest_share(ran: dict) -> float | None:
    """The busiest slice between two pace marks."""
    found = ran.get("slice_busy")
    values = [v for row in found.values() for v in row] if isinstance(found, dict) else []
    return max(values) if values else None


def save_outputs(work: Path, out: Path) -> None:
    """The evidence of the run; a capture over CAPTURE_LIMIT is kept compressed."""
    for name in ("p.log", "s.log", "plan.txt", "run.resc", "renode.log"):
        source = work / name
        if source.is_file():
            shutil.copyfile(source, out / name)
    frames = work / "frames.txt"
    if frames.is_file():
        if frames.stat().st_size > CAPTURE_LIMIT:
            with frames.open("rb") as source, gzip.open(out / "frames.txt.gz", "wb") as target:
                shutil.copyfileobj(source, target)
        else:
            shutil.copyfile(frames, out / "frames.txt")


def emulate(results: Results, seed: int, bench: Path) -> int:
    """Draw the plan, run Renode, judge its ending and the logs; the exit code."""
    plan = gen_plan.make(LEVEL, seed)
    plan_text = gen_plan.text(plan)
    plan_path = WORK / "plan.txt"
    plan_path.write_text(plan_text, encoding="ascii")
    planned_s = planned_seconds(plan)
    script = write_script(WORK / "fw.elf", plan_path, WORK, bench)
    ran = run_renode(script, WORK / "renode.log", timeout_s=wall_limit(), cpu_budget_s=cpu_budget(),
                     busy_limit=BUSY_LIMIT, args=("--disable-xwt", "--console", "--plain"), hold_stdin=True)
    save_outputs(WORK, OUT)
    renode_log, frames_path, plog_path = WORK / "renode.log", WORK / "frames.txt", WORK / "p.log"
    end_s = end_time(frames_path)
    results.run_info(
        seed=seed, end_s=end_s, planned_s=planned_s,
        virtual_seconds=None if end_s is None else round(end_s - gen_plan.T0_US / 1e6, 6),
        renode_exit=ran["exit_code"], renode_wall_seconds=ran["wall_seconds"],
        renode_cpu_seconds=ran["cpu_seconds"], renode_cpu_budget_seconds=ran.get("cpu_budget_seconds"),
        renode_busy_limit=BUSY_LIMIT, renode_busy=ran.get("busy", {}),
        renode_busy_largest_slice=largest_share(ran),
        renode_slice_cpu=ran.get("slice_cpu"), renode_slice_busy=ran.get("slice_busy"),
        renode_open_cpu=ran.get("open_cpu"), renode_last_mark_s=ran.get("last_mark_s"))
    print(f"renode: {ran}")
    frames = frames_path.read_text(encoding="ascii", errors="replace").splitlines(keepends=True) \
        if frames_path.is_file() else []
    ended = completion.judge(
        ran,
        [completion.TrustedLog("capture", frames_path, stamp=r"^STAMP (\d+)$", within_s=0.2, reached=False),
         completion.TrustedLog("capture end", frames_path, end=r"^END \d+$", reached=False),
         completion.TrustedLog("P log", plog_path, boot=r"^-?\d+ MODEL \d+ \d+",
                               stamp=r"^(\d+) STAMP$", within_s=0.2, reached=False),
         completion.TrustedLog("P log end", plog_path, end=r"^\d+ END(?: |$)", reached=False),
         completion.TrustedLog("script end", renode_log, end=r".*LABKIT-END [0-9a-f]{16} t=", reached=False)],
        planned_s=planned_s, participants="s")
    # completion.judge was asked first. A frame the board sent can end Renode (a 1-byte UDP
    # datagram to port 9) or swamp the trusted board; that is the firmware's doing, not a void
    # run, and it is decided before any void rule over the logs.
    own = wake_on_lan(renode_log) if not ended.complete else ""
    if not own:
        own = flood_sentence(frames)
    if own:
        results.run_info(last_trusted_event_s=ended.reached_s, planned_s=planned_s, ended_early_by="firmware")
        add(results, "run-completes", False, own)
        return results.stop_after("run-completes", checks.table(LEVEL), OUT)
    if not ended.complete:
        return ended.stop(results, checks.table(LEVEL), OUT)
    raw_frames = frames_path.read_text(encoding="ascii", errors="replace").splitlines(keepends=True) \
        if frames_path.is_file() else []
    raw_plog = open(plog_path, encoding="utf-8", errors="replace").readlines() \
        if plog_path.is_file() else []
    lines = (plan_text, raw_frames, raw_plog)
    found, verdict, why = checks.rows(lines, plan)
    if verdict == "void":
        own = own_void(raw_frames, why)
        if own:
            results.run_info(last_trusted_event_s=ended.reached_s, planned_s=ended.planned_s, logs_void=why)
            add(results, "run-completes", False, own)
            return results.stop_after("run-completes", checks.table(LEVEL), OUT)
        return void(results, f"the switch capture or P's log is void: {why}")
    capped = next(row for row in found if row["id"] == "run-completes")
    if capped["ok"]:
        ended.stop(results, checks.table(LEVEL), OUT)
    else:
        results.run_info(last_trusted_event_s=ended.reached_s, planned_s=ended.planned_s)
        add(results, "run-completes", False, capped["detail"])
    checks.record(results, lines, plan)
    return results.write(OUT)


def main() -> int:
    results = Results("streamgate", "StreamGate: a telemetry gate whose slow TCP client must not hurt the others",
                      variant=f"level-{LEVEL}")
    run_anyway = os.environ.get("SG_RUN_ANYWAY") == "1"
    results.run_info(matrix_only="SG_RUN_ANYWAY=1: a red host suite does not end this run" if run_anyway else "")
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
        bench = bench_elf()
        app, problem = assemble(WORK)
        cases = suite.cases(random.SystemRandom(), LEVEL)
        red = participant_steps(results, app, problem, cases, run_anyway)
        if not trusted.check(results):
            red = red or "comparison of the trusted files"
        if red:
            return results.stop_after(red, table, OUT)
        results.firmware(WORK / "fw.elf")
        # Drawn now, when nothing that ran for the participant is alive.
        seed = int(os.environ.get("SG_SEED") or secrets.randbelow(2**31 - 1) + 1)
        print(f"SG_SEED={seed} (replays this run)")
        return emulate(results, seed, bench)
    except Exception as error:  # noqa: BLE001 - platform failure is a void run, not a crash
        traceback.print_exc()
        results.infrastructure_error(f"{type(error).__name__}: {error}")
        results.not_judged(table, "not judged: the grader failed")
        return results.write(OUT)


if __name__ == "__main__":
    raise SystemExit(main())