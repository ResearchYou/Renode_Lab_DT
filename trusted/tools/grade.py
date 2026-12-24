#!/usr/bin/env python3
"""One graded run: build the station, judge its host suite, run the network, judge n7's log.

    QN_SEED=7 python3 -P grade.py --firmware /workspace/firmware --out /workspace/output

The order is the kit's (kit/SANDBOX.md). The participant's files are compiled and executed as a
user of their own, in a scratch directory, while nothing about the event exists; the verdict on
the host suite is computed here, not there. Then that user's processes are killed, the grader's
files are compared with what they were, and only then is the seed drawn (QN_SEED replays one) and
the event generated. A red stage ends the run: what comes after it is "not run".

Writes results.json, report.html, build.log and logs/ to --out. Exit status: 0 pass, 1 fail,
3 void (the platform could not judge the run). Of a run, the work directory keeps run/ (logs,
transmitters, truth.json) and checks.json.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import random
import re
import resource
import shutil
import signal
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True  # a new __pycache__ would be a changed trusted file
TOOLS = Path(__file__).resolve().parent
TRUSTED = TOOLS.parent
sys.path[:0] = [str(TOOLS), str(TRUSTED / "gen")]
# LABKIT_DIR is for the tests on a machine without /opt/labkit
sys.path.insert(0, os.environ.get("LABKIT_DIR", "/opt/labkit"))
from labkit import Results  # noqa: E402
from labkit.hostjudge import build_producer, judge, not_built  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox, SandboxError  # noqa: E402

import check_core  # noqa: E402
import draw_run  # noqa: E402
import hostsuite  # noqa: E402
import quake_gen  # noqa: E402

SCENARIO_ID = "quakenet"
SCENARIO_TITLE = "QuakeNet: earthquake early warning for Bucharest"
VARIANT = "core"
SECONDS = 45
BUILD_LIMITS = Limits(wall_s=420.0, cpu_s=600)
MAX_ELF = 16 << 20
# About five times what the reference needs on a free node (215 s).
RENODE_TIMEOUT_S = 1100.0

# id -> (group, weight, title, hint, section of the statement); docs/SCENARIO.md section 7.
CHECKS: dict[str, tuple[str, int, str, str, str]] = {
    "native-tests": (
        "build", 1, "The host suite passes on your quakenet.c",
        "Run it yourself: cd firmware/tests && make.",
        "What is already in the starter"),
    "build": ("build", 1, "The station firmware builds for stm32f4_disco", "", ""),
    "heartbeat-rate": (
        "functional", 1, "Every station sends a HEARTBEAT in every 10th superframe, to the end",
        "See serve_slot in src/main.c: a PICK due in the same superframe does not move it.",
        "TDMA timing"),
    "sync-accuracy": (
        "timing", 3, "Every HEARTBEAT time is within 2 ms of network time, also without beacons",
        "Offset and drift: see qn_sync_on_beacon and qn_sync_net_now in src/quakenet.c.",
        "Clocks: local time is not network time"),
    "tdma-discipline": (
        "timing", 3, "Every station frame is intact and its air time stays inside its own slot",
        "See serve_slot in src/main.c and TDMA timing in the statement.",
        "TDMA timing"),
    "pick-accuracy": (
        "functional", 3, "Every working station reports its P arrival within 100 ms, within 2 s",
        "The rule is in TODO 3 of the statement: see qn_detector_step in src/quakenet.c.",
        "Your task, 3. Detection"),
    "no-false-pick": (
        "robustness", 2, "No PICK without a P arrival, none from the dead sensor, one per event",
        "See qn_detector_step in src/quakenet.c: confirmation, and what a flat line gives.",
        "Your task, 3. Detection"),
    "sensor-health": (
        "robustness", 1, "The dead sensor is reported within 10 s, no other; the noise RMS is right",
        "See qn_health_step in src/quakenet.c.",
        "Your task, 4. Health"),
    "retransmit": (
        "robustness", 1, "A PICK without an ACK is repeated, at most 3 times, with the same seq",
        "See qn_retx_on_sent and qn_retx_on_ack in src/quakenet.c.",
        "TDMA timing, retransmission rule"),
    "trusted-inputs": ("security", 1, "The grader's own files are unchanged", "", ""),
}
RUN_CHECKS = check_core.CHECKS
# What the untouched starter passes: its host suite is red, so the network does not run.
STARTER_BASELINE = ("build",)
STATION_LOGS = tuple(f"n{k}.log" for k in (7, 1, 2, 3, 4, 5, 6))
ROWS = [{"id": i, "group": g, "weight": w, "title": t} for i, (g, w, t, _h, _s) in CHECKS.items()]


class Void(Exception):
    """The platform could not judge the run."""


def say(text: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] == {text}", file=sys.stderr, flush=True)


def add_check(results: Results, check_id: str, passed: bool | None, detail: str,
              **pair: Any) -> bool:
    group, weight, title, hint, see = CHECKS[check_id]
    return results.check(check_id, title, passed, group=group, weight=weight, detail=detail,
                         hint=hint, see=see, **pair)


def add_run_checks(results: Results, doc: dict[str, Any]) -> None:
    """The verdicts of check_core.py. One without a verdict voids the run, it is not a failure."""
    void = doc.get("void")
    found = {c.get("id"): c for c in doc.get("checks", [])}
    missing = [i for i in RUN_CHECKS if not isinstance(found.get(i, {}).get("passed"), bool)]
    if missing and not void:
        void = {"text": f"the validator gave no verdict on {', '.join(missing)}"}
    for check_id in RUN_CHECKS:
        if void:
            add_check(results, check_id, None, "not judged")
            continue
        c = found[check_id]
        add_check(results, check_id, c["passed"], str(c["detail"]), expected=c.get("expected", ""),
                  actual=c.get("actual", ""), at=c.get("at"))
    if void:
        results.infrastructure_error(void["text"], t=void.get("t"), events=void.get("events"))


def add_windows(results: Results, truth: dict[str, Any]) -> None:
    """What the run did to the stations, and when: the event is a new one in every run."""
    first, skips = truth["f5_first_sf"], truth["f5_skips"]
    p_s = [st["p_s"] for st in truth["stations"].values()]
    p1, p4 = (truth["stations"][s]["p_s"] for s in ("S1", "S4"))
    results.window("no beacons (F5)", first * 0.2, (first + skips) * 0.2,
                   checks=["sync-accuracy", "tdma-discipline", "heartbeat-rate"])
    results.window("truck at S3 (F1)", *quake_gen.F1_WINDOW_S, checks=["no-false-pick"])
    results.window("P wave crosses the network", min(p_s), max(p_s), checks=["pick-accuracy"])
    results.window("S4's PICK collides (F4), S1's stays unacknowledged (F6)", min(p1, p4),
                   max(p1, p4) + 2.0, checks=["retransmit"])


def build_station(box: Sandbox, firmware: Path, cache: Path | None, results: Results,
                  out: Path) -> bool:
    box.put(firmware, "app")
    shutil.rmtree(box.work / "app/build", ignore_errors=True)
    if cache is not None:
        box.put(cache, "zcache")  # results of Zephyr's compiler probes, no object code
    west = os.environ.get("WEST_PYTHON", "west")
    build = box.run([west, "build", "-p", "always", "-b", "stm32f4_disco", "-d", "build", "app",
                     "--", f"-DUSER_CACHE_DIR={box.work}/zcache"], limits=BUILD_LIMITS)
    log = out / "build.log"
    log.write_bytes(build.output)
    results.build(build.ok, seconds=round(build.seconds, 1), log_path=log)
    if build.ok:
        return True
    errors = [ln.strip() for ln in build.text.splitlines()
              if re.search(r"error:|undefined reference", ln)]
    add_check(results, "build", False, "see the compiler errors in the build log",
              expected="a station ELF", actual=errors[0] if errors else build.why())
    return False


def host_suite(box: Sandbox, results: Results) -> bool:
    made = build_producer(box, hostsuite.DRIVER, hostsuite.SOURCES, include=hostsuite.INCLUDE,
                          cflags=hostsuite.CFLAGS, libs=hostsuite.LIBS)
    cases = hostsuite.cases(random.Random(os.urandom(16)))
    suite = judge(box, cases) if made.ok else not_built(cases, made)
    group, weight, title, hint, see = CHECKS["native-tests"]
    first = suite.failed[0] if suite.failed else None
    return suite.check(results, "native-tests", title, group=group, weight=weight, hint=hint,
                       see=see, expected=f"{len(cases)} cases right" if first else "",
                       actual=f"{first.id}: {first.detail}" if first else "")


def draw_event(run: Path, n7: Path, seed: int | None) -> dict[str, Any]:
    seed = int.from_bytes(os.urandom(4), "little") if seed is None else seed
    say(f"draw the run of seed {seed}")
    truth = draw_run.write(draw_run.draw(seed, SECONDS), run, SECONDS)
    subprocess.run([sys.executable, "-P", str(TOOLS / "gen_resc.py"), "--n7", str(n7),
                    "--no-teststation", "--station-elf", str(run / "station.elf"),
                    "--stations", "1,2,3,4,5,6", "--resd-dir", str(run), "--truth",
                    str(run / "truth.json"), "--f4", "--f5", "--f6", "--f5-origin-ms",
                    str(truth["f5_origin_ms"]), "--f5-skips", str(truth["f5_skips"]),
                    "--seconds", str(SECONDS), "--out-dir", str(run)], check=True,
                   stdout=sys.stderr)
    return truth


def emulate(run: Path) -> bool:
    """Run Renode to the end of its script; False when it did not get there in time.

    stdin stays open and --plain is set: measured on qn05, a console at end of file keeps its log
    in memory (3 GB instead of 0.8), and the colour escapes double the time (453 s against 213).
    """
    limit = float(os.environ.get("RENODE_TIMEOUT", RENODE_TIMEOUT_S))
    console = run / "console.log"
    say(f"renode, {SECONDS} virtual s, S1..S6 and n7")
    started = time.monotonic()
    with console.open("wb") as log:
        renode = subprocess.Popen(["renode", "--disable-xwt", "--console", "--plain",
                                   str(run / "quakenet.resc")], stdin=subprocess.PIPE, stdout=log,
                                  stderr=subprocess.STDOUT, cwd=run, start_new_session=True)
        try:
            code = renode.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            code = None
        finally:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(renode.pid, signal.SIGKILL)
            renode.wait()
            renode.stdin.close()
    peak_gb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss * 1024 / 1e9
    say(f"renode ended after {time.monotonic() - started:.0f} s, exit status {code}, largest "
        f"process so far {peak_gb:.2f} GB")
    if code != 0:
        tail = check_core.read_lines(console)[-20:]
        print("\n".join(f"    | {line}" for line in tail), file=sys.stderr)
    if code:
        raise Void(f"Renode stopped with exit status {code}")
    return code == 0


def stalled(results: Results, run: Path) -> None:
    """The verdict on a run that Renode did not finish in time.

    n7 only sleeps, and 45 s of the reference take a fifth of the limit; what makes a run this slow
    is a station that never does. That is a failed run: a void one could be had again and again for
    the asking. It is void only if n7 did not run either."""
    lines = check_core.read_lines(run / "n7.log")
    reached = check_core.last_beacon_s(lines)
    if reached is None:
        raise Void("Renode did not finish in time, and n7 did not send a beacon")
    add_check(results, "heartbeat-rate", False,
              f"the run stood at {reached:.1f} of {SECONDS} virtual seconds when its time was up: a "
              "station that polls the clock or a register in a loop, without sleeping, does this",
              expected=f"{SECONDS} virtual seconds in the time limit", actual=f"{reached:.1f} s",
              at=reached)


def grade(args: argparse.Namespace, results: Results, work: Path) -> int:
    out: Path = args.out
    trusted = Manifest.take(args.trusted, args.quick)
    run = work / "run"
    run.mkdir(mode=0o700)
    with Sandbox(hide=[TRUSTED, work], protect=[*args.protect, out]) as box:
        say("build the station")
        if not build_station(box, args.firmware, args.cache, results, out):
            return results.stop_after("build", ROWS, out)
        say("host suite")
        if not host_suite(box, results):
            add_check(results, "build", True, "station ELF built")
            return results.stop_after("host suite", ROWS, out)
        try:
            box.fetch("build/zephyr/zephyr.elf", run / "station.elf", magic=b"\x7fELF",
                      max_size=MAX_ELF)
        except FetchError as err:
            add_check(results, "build", False, str(err), expected="an ELF file")
            return results.stop_after("build", ROWS, out)
    add_check(results, "build", True, "station ELF built")
    if not trusted.check(results):
        return results.stop_after("comparison of the grader's files", ROWS, out)

    # The event, only now: nothing of the participant runs any more, except inside Renode.
    truth = draw_event(run, args.n7, args.seed)
    results.run_info(virtual_seconds=SECONDS, seed=truth["run"]["seed"],
                     dead_station=truth["dead_station"])
    add_windows(results, truth)
    finished = emulate(run)
    for name in STATION_LOGS:
        if (run / name).is_file():
            results.log(name, run / name)
    if (run / "n7.log").is_file():
        (out / "logs").mkdir()
        shutil.copy(run / "n7.log", out / "logs/n7.log")
    if not finished:
        stalled(results, run)
        return results.stop_after("emulated run", ROWS, out)
    say("validate")
    doc = check_core.judge(run / "n7.log", run / "truth.json", run)
    (work / "checks.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    add_run_checks(results, doc)
    return results.write(out)


def write_void(results: Results, out: Path, text: str) -> int:
    say(f"VOID: {text}")
    for check_id in CHECKS:
        with contextlib.suppress(ValueError):  # a check that has its verdict keeps it
            add_check(results, check_id, None, "not judged")
    results.infrastructure_error(text)
    return results.write(out)


def parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--firmware", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--work", type=Path, default=Path("/tmp/qn-harness"))
    parser.add_argument("--n7", type=Path, default=TRUSTED / "n7.elf")
    parser.add_argument("--cache", type=Path, help="Zephyr's cache of compiler probes")
    parser.add_argument("--trusted", type=Path, action="append",
                        help="compared by content after the participant's code has run")
    parser.add_argument("--quick", type=Path, action="append", default=[],
                        help="the same by size and change time")
    parser.add_argument("--protect", type=Path, action="append", default=[],
                        help="checked to be closed to the participant's user for writing")
    args = parser.parse_args(argv)
    args.trusted = args.trusted or [TRUSTED]
    text = os.environ.pop("QN_SEED", "").strip()
    if text and not text.isdecimal():
        parser.error(f"QN_SEED must be a non-negative integer, not {text!r}")
    args.seed = int(text) if text else None
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    results = Results(SCENARIO_ID, SCENARIO_TITLE, variant=VARIANT)
    results.baseline(STARTER_BASELINE)
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html", "build.log"):
        (args.out / name).unlink(missing_ok=True)
    shutil.rmtree(args.out / "logs", ignore_errors=True)
    shutil.rmtree(args.work, ignore_errors=True)
    args.work.mkdir(mode=0o700, parents=True)
    try:
        return grade(args, results, args.work)
    except (SandboxError, Void, check_core.InfrastructureError) as err:
        return write_void(results, args.out, str(err))
    except Exception as err:  # noqa: BLE001 - a crash of the grader is never the student's
        traceback.print_exc()
        return write_void(results, args.out, f"the grader crashed: {err!r}")


if __name__ == "__main__":
    raise SystemExit(main())
