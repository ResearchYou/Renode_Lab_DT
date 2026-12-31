#!/usr/bin/env python3
"""One graded run: build the station, judge its host suite, run the network, judge n7's log.

    QN_SEED=7 python3 -P grade.py --firmware /workspace/firmware --out /workspace/output

The order is the kit's (kit/SANDBOX.md). The participant's files are compiled and executed as a
user of their own, in a scratch directory, while nothing about the event exists; the verdict on
the host suite is computed here, not there. Then that user's processes are killed, the grader's
files are compared with what they were, and only then is the seed drawn (QN_SEED replays one) and
the event generated. A red stage ends the run: what comes after it is "not run".

QN_MATRIX=1 is for mutant matrices only: the run goes on after a red host suite, so that a row which
expects a red suite and a red run check shows both. The verdict stays "fail", results.json says
run.matrix_after_red_suite. Whoever starts the container sets it; it is taken out of the environment
before anything of the participant runs.

Writes results.json, report.html, build.log and logs/ to --out. Exit status: 0 pass, 1 fail,
3 void (the platform could not judge the run). Of a run, the work directory keeps run/ (logs,
transmitters, truth.json) and checks.json.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True  # a new __pycache__ would be a changed trusted file
TOOLS = Path(__file__).resolve().parent
TRUSTED = TOOLS.parent
sys.path[:0] = [str(TOOLS), str(TRUSTED / "gen"), str(TRUSTED)]
# LABKIT_DIR is for the tests on a machine without /opt/labkit
sys.path.insert(0, os.environ.get("LABKIT_DIR", "/opt/labkit"))
from labkit import Results as LabkitResults, completion  # noqa: E402
from labkit.hostjudge import build_producer, judge, not_built  # noqa: E402
from labkit.resc import RENODE_ARGS, Resc, run_renode  # noqa: E402
from labkit.sandbox import FetchError, Limits, Manifest, Sandbox, SandboxError  # noqa: E402

import bench as bench_tool  # noqa: E402
import bench_traces  # noqa: E402
import check_core  # noqa: E402
import draw_run  # noqa: E402
import hostsuite  # noqa: E402
import quake_gen  # noqa: E402
import stationbench.judge_run as station_judge  # noqa: E402
import stationbench.make_run as station_make  # noqa: E402

SCENARIO_ID = "quakenet"
SCENARIO_TITLE = "QuakeNet: earthquake early warning for Bucharest"
VARIANTS = {1: "core", 2: "level 2"}
SECONDS = 45
AUDIT_SECONDS = 62.0
BUILD_LIMITS = Limits(wall_s=420.0, cpu_s=600)
MAX_ELF = 16 << 20
# Processor time of the reference's whole pod: 274 s (qn05), 239 s (qn08). Three times the first is
# the budget of Renode alone; a loaded node adds wall time, not processor time.
CPU_BUDGET_S = 820.0
RENODE_TIMEOUT_S = 1300.0
BENCH_SECONDS = 6.0
BENCH_TIMEOUT_S = 180.0
BENCH_CPU_BUDGET_S = 120.0
# The machines that run the participant's firmware (gen_resc.py); n7 is ours.
PARTICIPANTS = r"n[1-6]"

# id -> (group, weight, title, hint, section of the statement); docs/SCENARIO.md section 7.
CHECKS: dict[str, tuple[str, int, str, str, str]] = {
    "native-tests": (
        "build", 1, "The host suite passes on your quakenet.c",
        "Run it yourself: cd firmware/tests && make.",
        "What is already in the starter"),
    "detector-bench": (
        "functional", 3, "The detector passes the bench traces",
        "See the detector bench in the statement: every pick within 100 ms of the specified detector's, none where it has none.",
        "Your task, 3. Detection"),
    "station-audit": (
        "functional", 3, "The station's picks on the bench traces",
        "The run that decides the grade has this stage: QN_AUDIT=1. Your station firmware plays the eight bench traces; every pick within 100 ms of the specified detector's, none where it has none.",
        "The audit"),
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
        "timing", 3, "Every station frame is intact and starts early enough in its own slot",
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
        "robustness", 1, "The sensor that dies is reported within 7 s, none that works; the noise RMS is right",
        "See qn_health_step in src/quakenet.c.",
        "Your task, 4. Health"),
    "retransmit": (
        "robustness", 1, "A PICK without an ACK is repeated, at most 3 times, with the same seq",
        "See qn_retx_on_sent and qn_retx_on_ack in src/quakenet.c.",
        "TDMA timing, retransmission rule"),
    "trusted-inputs": ("security", 1, "The grader's own files are unchanged", "", ""),
    completion.CHECK_ID: ("robustness", 1, completion.TITLE, "", ""),
}
# Level 2 adds these; its starter is level 1's reference.
CHECKS_L2: dict[str, tuple[str, int, str, str, str]] = {
    "beacon-resync": (
        "robustness", 3, "A beacon behind junk is understood at once",
        "See qn_rx_feed in src/quakenet.c, and what a start byte with a wrong length does to it.",
        "Your task, 1. The beacon parser"),
    "peak-accuracy": (
        "functional", 1, "The PICK carries the peak of the second after the pick, within 20 %",
        "See qn_pick_peak in src/quakenet.c.", "Your task, 3. Peak and displacement"),
    "pd-accuracy": (
        "functional", 3, "One AMP per working station, within 5 s, its Pd within a factor 1.5",
        "See qn_pd_step in src/quakenet.c: which part of the noise survives two integrations?",
        "Your task, 3. Peak and displacement"),
}
L2_TEXTS = {
    "pick-accuracy": ("Every working station reports its P arrival within 100 ms, within 3 s",
                      "Your task, 2. The detector"),
    "no-false-pick": ("No PICK without a P arrival, none from the knock at S5, one per event",
                      "Your task, 2. The detector"),
}
# What the untouched starter passes: its host suite is red, so the network does not run.
STARTER_BASELINE = ("build",)
STATION_LOGS = tuple(f"n{k}.log" for k in (7, 1, 2, 3, 4, 5, 6))


class Results(LabkitResults):
    """labkit.Results with the audit stage off: station-audit is reported not run but is not
    part of the score total, so a run without QN_AUDIT has qn19's score and exit code."""

    @staticmethod
    def _counted(check: dict[str, Any]) -> bool:
        if check.get("stage_off"):
            return False
        return check["passed"] is not None or check.get("not_run", False)

    def passed(self) -> bool:
        if self._void:
            return False
        return self._build["ok"] is not False and all(
            c["passed"] for c in self._checks if c["required"] and self._counted(c))

    def _score(self) -> tuple[int, int, float]:
        judged = [c for c in self._checks if self._counted(c)]
        earned = sum(c["weight"] for c in judged if c["passed"])
        possible = sum(c["weight"] for c in judged)
        percent = round(100 * earned / possible, 1) if possible else 0.0
        return earned, possible, percent

    def _task(self) -> dict[str, Any] | None:
        if self._baseline is None:
            return None
        starter = set(self._baseline)
        judged = [c for c in self._checks if self._counted(c)]
        beyond = [c for c in judged if c["id"] not in starter]
        possible = sum(c["weight"] for c in beyond)
        earned = sum(c["weight"] for c in beyond if c["passed"])
        return {
            "baseline_ids": [i for i in self._baseline if i in self._ids],
            "unknown_baseline_ids": [i for i in self._baseline if i not in self._ids],
            "checks_passed": sum(1 for c in beyond if c["passed"]),
            "checks_total": len(beyond),
            "points_earned": earned,
            "points_possible": possible,
            "percent": round(100 * earned / possible, 1) if possible else 0.0,
            "regressions": [c["id"] for c in judged if c["id"] in starter and c["passed"] is False],
        }


STAGE_OFF_DETAIL = "the audit run only (set QN_AUDIT=1 to run this stage)"


def add_stage_off(results: Results, level: int) -> None:
    """Report station-audit as a check whose stage did not run, without its weight in the score."""
    if "station-audit" in results._ids:
        return
    group, weight, title, hint, see = checks_of(level)["station-audit"]
    results._ids.add("station-audit")
    results._checks.append({
        "id": "station-audit", "title": title, "group": group, "passed": None, "weight": weight,
        "required": True, "detail": STAGE_OFF_DETAIL, "evidence": [], "hint": hint,
        "not_run": True, "stage_off": True, "see": see,
    })
    print(f"[NOT RUN] {title}: {STAGE_OFF_DETAIL}")


def rows_to_stop(level: int, audit: bool) -> list[dict[str, Any]]:
    rows = rows_of(level)
    if not audit:
        rows = [r for r in rows if r["id"] != "station-audit"]
    return rows


def checks_of(level: int) -> dict[str, tuple[str, int, str, str, str]]:
    if level == 1:
        return CHECKS
    both = {**CHECKS, **CHECKS_L2}
    for i, (title, see) in L2_TEXTS.items():
        both[i] = (*both[i][:2], title, both[i][3], see)
    return both


def rows_of(level: int) -> list[dict[str, Any]]:
    return [{"id": i, "group": g, "weight": w, "title": t}
            for i, (g, w, t, _h, _s) in checks_of(level).items()]


def say(text: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] == {text}", file=sys.stderr, flush=True)


def add_check(results: Results, check_id: str, passed: bool | None, detail: str,
              level: int = 1, **pair: Any) -> bool:
    group, weight, title, hint, see = checks_of(level)[check_id]
    return results.check(check_id, title, passed, group=group, weight=weight, detail=detail,
                         hint=hint, see=see, **pair)


def add_run_checks(results: Results, doc: dict[str, Any], level: int = 1) -> None:
    """The verdicts of check_core.py. One without a verdict voids the run, it is not a failure."""
    void = doc.get("void")
    found = {c.get("id"): c for c in doc.get("checks", [])}
    run_checks = check_core.checks_of(level)
    missing = [i for i in run_checks if not isinstance(found.get(i, {}).get("passed"), bool)]
    if missing and not void:
        void = {"text": f"the validator gave no verdict on {', '.join(missing)}"}
    for check_id in run_checks:
        if void:
            add_check(results, check_id, None, "not judged", level)
            continue
        c = found[check_id]
        add_check(results, check_id, c["passed"], str(c["detail"]), level,
                  expected=c.get("expected", ""),
                  actual=c.get("actual", ""), at=c.get("at"))
    if void:
        results.infrastructure_error(void["text"], t=void.get("t"), events=void.get("events"))


def add_windows(results: Results, truth: dict[str, Any]) -> None:
    """What the run did to the stations, and when: the event is a new one in every run."""
    first, skips = truth["f5_first_sf"], truth["f5_skips"]
    p_s = [st["p_s"] for st in truth["stations"].values()]
    results.window("no beacons (F5)", first * 0.2, (first + skips) * 0.2,
                   checks=["sync-accuracy", "tdma-discipline", "heartbeat-rate"])
    results.window("truck at S3 (F1)", *quake_gen.F1_WINDOW_S, checks=["no-false-pick"])
    for key, title, check in (("f9", "pump at {} runs harder (F9)", "no-false-pick"),
                              ("f10", "lid of {} (F10)", "sensor-health")):
        if key in truth:
            results.window(title.format(truth[key]["station"]), truth[key]["start_s"],
                           truth[key]["end_s"], checks=[check])
    results.window("P wave crosses the network", min(p_s), max(p_s), checks=["pick-accuracy"])
    results.window("S4's PICK collides (F4), ACKs of PICKs are lost (F6)", min(p_s), max(p_s) + 2.5,
                   checks=["retransmit"])
    if truth.get("level") == 2:
        p1 = truth["stations"]["S1"]["p_s"]
        for i in range(check_core.F7_CUTS):
            sf = 10 * (truth["f7_cut"] + i) - 1
            results.window(f"beacon cut off (F7, {i + 1} of 4)", sf * 0.2, sf * 0.2 + 0.2,
                           checks=["sync-accuracy"])
        results.window("junk before the beacons that answer S1 (F7)", p1, p1 + 3.0,
                       checks=["beacon-resync"])
        results.window("knock at S5 (F8)", truth["f8"]["start_s"], truth["f8"]["end_s"],
                       checks=["no-false-pick"])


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


def build_bench(box: Sandbox, firmware: Path, cache: Path | None, run: Path,
                work: Path) -> str:
    """Stage trusted/bench with the participant's quakenet.c and headers and build it in the
    sandbox; returns "" when the ELF was fetched, else the compiler's complaint."""
    stage = work / "bench_stage"
    shutil.copytree(TRUSTED / "bench", stage, ignore=shutil.ignore_patterns("host_driver.c"))
    (stage / "src" / "quakenet.c").unlink(missing_ok=True)
    shutil.copy(firmware / "src" / "quakenet.c", stage / "src" / "quakenet.c")
    inc = stage / "include"
    inc.mkdir(exist_ok=True)
    for h in (firmware / "include").glob("*.h"):
        shutil.copy(h, inc / h.name)
    box.put(stage, "bench")
    shutil.rmtree(stage, ignore_errors=True)
    if cache is not None:
        box.put(cache, "bench_zcache")
    west = os.environ.get("WEST_PYTHON", "west")
    built = box.run([west, "build", "-p", "always", "-b", "stm32f4_disco", "-d", "bench_build",
                     "bench", "--", f"-DUSER_CACHE_DIR={box.work}/bench_zcache"], limits=BUILD_LIMITS)
    if not built.ok:
        errors = [ln.strip() for ln in built.text.splitlines()
                  if re.search(r"error:|undefined reference", ln)]
        return errors[0] if errors else built.why()
    try:
        box.fetch("bench_build/zephyr/zephyr.elf", run / "bench.elf", magic=b"\x7fELF",
                  max_size=MAX_ELF)
    except FetchError as err:
        return str(err)
    return ""


def emulate_bench(run: Path, bench_elf: Path, traces_: list[bench_traces.Trace],
                  seed: int = 1) -> str:
    """Run the detector bench in Renode with the traces of the drawn run; return its log."""
    trace_text = ""
    data = run / "bench_traces.bin"
    data.write_bytes(bench_traces.encode(traces_, seed))
    script = Resc()
    script.comment("QuakeNet detector bench, one station board, no sensor and no radio")
    renode_dir = Path(shutil.which("renode") or "renode").resolve().parent
    script.path_add(str(renode_dir))
    script.path_add(str(renode_dir / "platforms/boards"))
    script.raw("emulation SetGlobalSerialExecution true")
    script.mach_create("bench")
    script.mach_set("bench")
    script.platform("stm32f4_discovery-kit.repl")
    script.load_elf(str(bench_elf.resolve()))
    script.raw(f"sysbus LoadBinary @{data.resolve()} 0x{bench_traces.DATA_ADDR:08X}")
    script.uart_file("usart2", str((run / "bench.log").resolve()))
    script.run_for(BENCH_SECONDS)
    script.finish(BENCH_SECONDS)
    script.write(run / "bench.resc")
    say(f"detector bench, {bench_traces.TRACE_COUNT} traces")
    info = run_renode(run / "bench.resc", run / "bench-console.log", hold_stdin=True,
                      args=(*RENODE_ARGS, "--plain"), timeout_s=BENCH_TIMEOUT_S,
                      cpu_budget_s=BENCH_CPU_BUDGET_S)
    say(f"bench renode: {json.dumps(info)}")
    try:
        trace_text = (run / "bench.log").read_text(errors="replace")
    except OSError:
        trace_text = ""
    return trace_text


def host_suite(box: Sandbox, results: Results, level: int) -> bool:
    made = build_producer(box, hostsuite.DRIVER, hostsuite.SOURCES, include=hostsuite.INCLUDE,
                          cflags=(*hostsuite.CFLAGS, f"-DQN_LEVEL={level}"), libs=hostsuite.LIBS)
    cases = hostsuite.cases(random.Random(os.urandom(16)), level)
    suite = judge(box, cases) if made.ok else not_built(cases, made)
    group, weight, title, hint, see = CHECKS["native-tests"]
    first = suite.failed[0] if suite.failed else None
    return suite.check(results, "native-tests", title, group=group, weight=weight, hint=hint,
                       see=see, expected=f"{len(cases)} cases right" if first else "",
                       actual=f"{first.id}: {first.detail}" if first else "")


def draw_event(run: Path, n7: Path, seed: int | None, level: int) -> dict[str, Any]:
    seed = int.from_bytes(os.urandom(4), "little") if seed is None else seed
    say(f"draw the run of seed {seed}")
    truth = draw_run.write(draw_run.draw(seed, SECONDS, level), run, SECONDS)
    subprocess.run([sys.executable, "-P", str(TOOLS / "gen_resc.py"), "--n7", str(n7),
                    "--no-teststation", "--station-elf", str(run / "station.elf"),
                    "--stations", "1,2,3,4,5,6", "--resd-dir", str(run), "--truth",
                    str(run / "truth.json"), "--f4", "--f5", "--f6", "--f5-origin-ms",
                    str(truth["f5_origin_ms"]), "--f5-skips", str(truth["f5_skips"]),
                    "--f7-cut", str(truth.get("f7_cut", 0)),
                    "--f7-nacks", str(truth.get("f7_nacks", 0)),
                    "--seconds", str(SECONDS), "--out-dir", str(run)], check=True,
                   stdout=sys.stderr)
    return truth


def emulate(run: Path) -> completion.Completion:
    """Run Renode and say whether it came to its end, and if not, who ended it (kit/SANDBOX.md).

    stdin stays open and --plain is set: measured on qn05, a console at end of file keeps its log
    in memory (3 GB instead of 0.8), and the colour escapes double the time (453 s against 213).
    """
    say(f"renode, {SECONDS} virtual s, S1..S6 and n7")
    info = run_renode(run / "quakenet.resc", run / "console.log", hold_stdin=True,
                      args=(*RENODE_ARGS, "--plain"),
                      timeout_s=float(os.environ.get("RENODE_TIMEOUT", RENODE_TIMEOUT_S)),
                      cpu_budget_s=float(os.environ.get("QN_CPU_BUDGET", CPU_BUDGET_S)))
    say(f"renode: {json.dumps(info)}")
    # n7 only listens and sleeps; it sends a beacon every 0.2 s whatever the stations do.
    ending = completion.judge(info, [completion.TrustedLog(
        "network controller n7", run / "n7.log", boot=r"N7 boot ",
        stamp=r"N7 t=(\d+) tx type=BEACON", within_s=0.5)], planned_s=SECONDS,
        participants=PARTICIPANTS)
    if not ending.complete:
        tail = check_core.read_lines(run / "console.log")[-20:]
        print("\n".join(f"    | {line}" for line in tail), file=sys.stderr)
    return ending


def run_audit(run: Path, results: Results, out: Path, args: argparse.Namespace,
              truth: dict[str, Any], work: Path) -> int | None:
    """The audit stage (QN_AUDIT=1): two more 62 s Renode runs with the network run's own station
    ELF on the eight bench traces, carrying the seed's F5 gap and F6 lost ACKs. None when judged;
    the exit code of a void run when Renode or the generator failed."""
    audit_dir = run / "audit"
    shutil.rmtree(audit_dir, ignore_errors=True)
    drift = {name: int(st["drift_ppm"]) for name, st in truth["stations"].items()}
    summary = station_make.write_runs(
        audit_dir, truth["run"]["seed"], args.level, n7=args.n7, station_elf=run / "station.elf",
        gen_resc=TOOLS / "gen_resc.py", audit=True, drift_ppm=drift,
        f5_first_sf=truth["f5_first_sf"], pick_nacks=truth["pick_nacks"])
    assert summary["runs"][1]["resd"] and summary["faults"]
    for spec in summary["runs"]:
        d = Path(spec["dir"])
        done = subprocess.run(spec["command"], cwd=str(work), capture_output=True, text=True,
                              check=False)
        (d / "gen_resc.txt").write_text(done.stdout + done.stderr, encoding="utf-8")
        if done.returncode:
            text = f"audit run {spec['name']}: gen_resc.py exited {done.returncode}"
            results.infrastructure_error(text)
            add_check(results, "station-audit", None, "not judged: " + text, args.level)
            return results.write(out)
        say(f"audit renode {spec['name']}, {AUDIT_SECONDS:g} virtual s, S1..S6 and n7")
        info = run_renode(d / "quakenet.resc", d / "console.log", hold_stdin=True,
                          args=(*RENODE_ARGS, "--plain"),
                          timeout_s=float(os.environ.get("RENODE_TIMEOUT", RENODE_TIMEOUT_S)),
                          cpu_budget_s=float(os.environ.get("QN_CPU_BUDGET", CPU_BUDGET_S)))
        (d / "renode_metrics.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
        say(f"audit renode {spec['name']}: {json.dumps(info)}")
        ending = completion.judge(info, [completion.TrustedLog(
            "network controller n7", d / "n7.log", boot=r"N7 boot ",
            stamp=r"N7 t=(\d+) tx type=BEACON", within_s=0.5)], planned_s=AUDIT_SECONDS,
            participants=PARTICIPANTS)
        if (d / "n7.log").is_file():
            (out / "logs").mkdir(exist_ok=True)
            shutil.copy(d / "n7.log", out / f"logs/audit-{spec['name']}-n7.log")
        if not ending.complete:
            text = f"audit run {spec['name']}: {ending.text}"
            results.infrastructure_error(text, t=ending.reached_s, events=ending.evidence)
            add_check(results, "station-audit", None, "not judged: " + text, args.level)
            return results.write(out)
    res = station_judge.judge_result(audit_dir, truth["run"]["seed"], args.level, layout="audit")
    if res["ok"]:
        detail = f"all {res['total']} traces right"
    else:
        parts = []
        for w in res["wrong"]:
            want = ",".join(map(str, w["expected"])) or "none"
            got = ",".join(map(str, w["got"])) or "none"
            label = f"trace {w['trace']} ({w['kind']}"
            label += f" {w['disturbance']})" if w["disturbance"] else ")"
            parts.append(f"{label}: expected {want}, got {got}")
        detail = "; ".join(parts)
    if args.level == 2:
        detail += ("; level 2 judges the picks only: the PICK frame carries the pick time and peak "
                   "(ide/problem/problem.md:156), Pd is in AMP (levels/2/problem/problem.md:83)")
    add_check(results, "station-audit", res["ok"], detail, args.level)
    return None


def grade(args: argparse.Namespace, results: Results, work: Path) -> int:
    out: Path = args.out
    rows = rows_to_stop(args.level, args.audit)
    trusted = Manifest.take(args.trusted, args.quick)
    run = work / "run"
    run.mkdir(mode=0o700)
    with Sandbox(hide=[TRUSTED, work], protect=[*args.protect, out]) as box:
        say("build the station")
        if not build_station(box, args.firmware, args.cache, results, out):
            if not args.audit:
                add_stage_off(results, args.level)
            return results.stop_after("build", rows, out)
        say("detector bench build")
        bench_err = build_bench(box, args.firmware, args.cache, run, work)
        say("host suite")
        suite_ok = host_suite(box, results, args.level)
        if not suite_ok and args.matrix:
            say("host suite red; going on because QN_MATRIX is set (mutant matrix, no participant's run)")
            results.run_info(matrix_after_red_suite=True)
        elif not suite_ok:
            add_check(results, "build", True, "station ELF built")
            if not args.audit:
                add_stage_off(results, args.level)
            return results.stop_after("host suite", rows, out)
        try:
            box.fetch("build/zephyr/zephyr.elf", run / "station.elf", magic=b"\x7fELF",
                      max_size=MAX_ELF)
        except FetchError as err:
            add_check(results, "build", False, str(err), expected="an ELF file")
            if not args.audit:
                add_stage_off(results, args.level)
            return results.stop_after("build", rows, out)
    results.firmware(run / "station.elf")
    add_check(results, "build", True, "station ELF built")
    if not trusted.check(results):
        if not args.audit:
            add_stage_off(results, args.level)
        return results.stop_after("comparison of the grader's files", rows, out)

    # The event, only now: nothing of the participant runs any more, except inside Renode.
    truth = draw_event(run, args.n7, args.seed, args.level)
    fields: dict[str, Any] = {"virtual_seconds": SECONDS, "seed": truth["run"]["seed"],
                              "dead_station": truth["dead_station"],
                              "dead_from_s": truth["dead_from_s"]}
    if args.audit:
        fields["audit"] = True
    results.run_info(**fields)
    add_windows(results, truth)
    ending = emulate(run)
    for name in STATION_LOGS:
        if (run / name).is_file():
            results.log(name, run / name)
    if (run / "n7.log").is_file():
        (out / "logs").mkdir()
        shutil.copy(run / "n7.log", out / "logs/n7.log")
    if not ending.complete and not args.audit:
        add_stage_off(results, args.level)
    code = ending.stop(results, rows, out)
    if code is not None:
        return code
    seed = truth["run"]["seed"]
    traces_ = bench_traces.traces(seed, args.level)
    if bench_err:
        add_check(results, "detector-bench", False,
                  f"the bench firmware did not build: {bench_err}", args.level)
    else:
        bench_text = emulate_bench(run, run / "bench.elf", traces_, seed)
        if (run / "bench.log").is_file():
            (out / "logs").mkdir(exist_ok=True)
            shutil.copy(run / "bench.log", out / "logs/bench.log")
        bench_ok, bench_detail = bench_tool.judge(bench_text, traces_)
        add_check(results, "detector-bench", bench_ok, bench_detail, args.level)
    say("validate")
    doc = check_core.judge(run / "n7.log", run / "truth.json", run)
    (work / "checks.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    add_run_checks(results, doc, args.level)
    if args.audit:
        if results.void:
            add_check(results, "station-audit", None, "not judged: the network run is void",
                      args.level)
        else:
            code = run_audit(run, results, out, args, truth, work)
            if code is not None:
                return code
    else:
        add_stage_off(results, args.level)
    return results.write(out)


def write_void(results: Results, out: Path, text: str, level: int, audit: bool = True) -> int:
    say(f"VOID: {text}")
    if not audit:
        add_stage_off(results, level)
    results.not_judged(rows_to_stop(level, audit), "not judged")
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
    parser.add_argument("--level", type=int, choices=(1, 2), help="default: the image's, from "
                        "the file `level` next to n7.elf; 1 without one")
    args = parser.parse_args(argv)
    if args.level is None:
        baked = TRUSTED / "level"
        args.level = int(baked.read_text()) if baked.is_file() else 1
    args.trusted = args.trusted or [TRUSTED]
    text = os.environ.pop("QN_SEED", "").strip()
    if text and not text.isdecimal():
        parser.error(f"QN_SEED must be a non-negative integer, not {text!r}")
    args.seed = int(text) if text else None
    args.matrix = os.environ.pop("QN_MATRIX", "") == "1"
    args.audit = os.environ.pop("QN_AUDIT", "") == "1"
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    results = Results(SCENARIO_ID, SCENARIO_TITLE, variant=VARIANTS[args.level])
    results.baseline(STARTER_BASELINE)
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ("results.json", "report.html", "build.log"):
        (args.out / name).unlink(missing_ok=True)
    shutil.rmtree(args.out / "logs", ignore_errors=True)
    shutil.rmtree(args.work, ignore_errors=True)
    args.work.mkdir(mode=0o700, parents=True)
    try:
        return grade(args, results, args.work)
    except (SandboxError, check_core.InfrastructureError) as err:
        return write_void(results, args.out, str(err), args.level, args.audit)
    except Exception as err:  # noqa: BLE001 - a crash of the grader is never the student's
        traceback.print_exc()
        return write_void(results, args.out, f"the grader crashed: {err!r}", args.level, args.audit)


if __name__ == "__main__":
    raise SystemExit(main())
