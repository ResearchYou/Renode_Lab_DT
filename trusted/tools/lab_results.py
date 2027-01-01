#!/usr/bin/env python3
"""Write /workspace/output/results.json and report.html in labkit's format for VoltChain.

    lab_results.py --dump /tmp/vc/dump --output /workspace/output \
        [--build-log /tmp/vc/bmu.build.log] [--build-failed REASON] \
        [--trusted-changed FILE] [--renode-run FILE] [--run-exit 0] [--phase-us 0]

The checks are `run-completes` (labkit.completion: did the emulated run come to its end?) and the
17 lines of trusted/tools/check_bms.py (12 protocol checks and 5 physics checks), with the ids,
groups and weights of docs/SCENARIO.md section 8. Standard output is
the `<id>: PASS|FAIL|NOT JUDGED <details>` lines of check_bms.py (or the `build: FAIL` line
when the build failed); labkit's [PASS]/[FAIL]/[NOT JUDGED] and LAB_RESULT lines go to
stderr. Exits 0 pass, 1 fail, 3 void: the trusted side did not run to its end, its replay
differs from its own logs, or a check raised.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, "/opt/labkit")
from labkit import Results, __version__ as labkit_version, completion  # noqa: E402

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import check_bms  # noqa: E402

SCENARIO_ID = "stm32f4-multi-bms-daisy-chain"
SCENARIO_TITLE = "VoltChain: battery management over a daisy chain"
# gen_resc.py creates n0 (the participant's BMU) and the trusted nodes n1..n5.
PARTICIPANTS = r"n0"

# docs/SCENARIO.md section 8: id -> (group, weight, title, hint)
CHECKS: dict[str, tuple[str, int, str, str]] = {
    "chain-crc": ("functional", 2, "No BMU frame with a bad CRC or length on any link",
                  "Every frame is 0xA5, len, cmd, addr, payload and CRC-16/CCITT-FALSE (see chain.c)."),
    "auto-address": ("functional", 1, "AUTO_ADDRESS once at startup, all four CMUs addressed before the first READ",
                     "Walk AUTO_ADDRESS from address 1 and wait for the count answer from the last CMU."),
    "measure-rate": ("timing", 2, "SNAPSHOT/READ_ALL pairs every 100 ms +-10 ms (median), p95 <= 130 ms",
                     "Run the 100 ms measurement slot on a fixed schedule, not from the end of the previous read."),
    "snapshot-sync": ("timing", 1, "READ_ALL within 20 ms after its SNAPSHOT",
                      "Send READ_ALL 2 ms after the SNAPSHOT frame."),
    "limits-rate": ("timing", 1, "LIMITS at least every 150 ms; no PDU WATCHDOG",
                    "Send LIMITS to the PDU every 100 ms slot."),
    "precharge": ("safety", 3, "Mains closed only after precharge; F6 found in 380-470 ms, retried once 180-220 ms later, F6 flag set",
                  "Request precharge, wait 400 ms for the bus voltage, open all, retry once after 200 ms, report bit 0 in STATUS."),
    "charge-taper": ("safety", 3, "No cell above 4.20 V; taper steps match the table within 200 ms",
                     "Use the per-cell maximum voltage and step the charge limit down (12 A, 6 A, 2 A, 0 A)."),
    "undervoltage": ("safety", 3, "No cell below 2.80 V; cell 6 stays above 2.85 V",
                     "Use the per-cell minimum voltage for the discharge derating table."),
    "thermal": ("safety", 3, "No module above 60 degC; derating active within 200 ms of crossing 50 degC",
                "Use the hottest module temperature in the discharge derating table."),
    "comms-loss": ("robustness", 2, "F4: limits 0 within 700 ms, PING localisation, comms-loss flag, no contactor opening, back within 300 ms",
                   "When a module goes missing, set both limits to 0, PING to localise the break and report bit 1 in STATUS."),
    "bad-record": ("robustness", 1, "F5: re-read within 100 ms; F8: repeated in the slot; F9 stale seq: limits 0/0, then recover",
                   "Drop bad-CRC frames and retry; treat a repeated seq as stale, zero the limits and recover on the next fresh round."),
    "contactor-under-load": ("safety", 2, "F7: OV flag, mains open once the current was within 50 A for 120 ms, never earlier",
                             "On an over-voltage set the OV flag, wait until |I| has been <= 50 A for 120 ms, then open."),
    "limits-table": ("safety", 3, "Every LIMITS frame follows the derating tables for the records received (F10)",
                     "Smallest and largest cell and hottest module of the latest round, both tables, and the charge latch."),
    "status-report": ("functional", 1, "STATUS carries the voltages, temperature and OV/UV/OT flags of the records received",
                      "Fill STATUS from the latest valid round: smallest and largest cell, hottest module, protection flags."),
    "soc-accuracy": ("functional", 2, "STATUS SoC within +-5% in >= 90% of samples, +-2% after the rest; a STATUS every 500 ms, gap at most 650 ms",
                     "Coulomb-count from the shunt current and apply OCV correction after 2 s of rest."),
    "balancing": ("efficiency", 2, "Only cells > min + 15 mV bled, <= 2 per module, none during discharge; cell 13 bled in the rest",
                  "Balance only in rest or charge taper, at most two cells per module, re-evaluated every 1 s."),
    "chain-utilization": ("efficiency", 1, "Chain busy < 40% (bytes x 11 bits / 115200 baud)",
                          "Keep the polling schedule at 100 ms and avoid redundant frames."),
}


# The first pair that disagrees, for the report: (check, pattern of its failure message, what the
# statement asks, what the pattern's groups say). A message without a row here has only its detail.
PAIRS: tuple[tuple[str, str, str, str], ...] = (
    ("measure-rate", r"median ([\d.]+) ms", "median gap 100 ms +-10 ms", "{0} ms"),
    ("measure-rate", r"p95 ([\d.]+) ms", "p95 gap at most 130 ms", "{0} ms"),
    ("measure-rate", r"(\d+) SNAPSHOT pairs .*, (\d+) on a 100 ms grid", "{1} pairs, at most 1 missing", "{0} pairs"),
    ("limits-rate", r"LIMITS gap (\d+) ms", "at most 150 ms between LIMITS frames", "{0} ms"),
    ("precharge", r": (\d+) ms after precharge", "all contactors open 380 to 470 ms after the precharge request", "{0} ms"),
    ("precharge", r": (\d+) ms after all-open", "the retry 180 to 220 ms after all contactors opened", "{0} ms"),
    ("contactor-under-load", r"mains opened, ([\d.]+) A true", "at most 50 A for 120 ms before an opening", "{0} A"),
    ("contactor-under-load", r"mains (never opened|opened at [\d.]+s)", "mains open within 500 ms after 120 ms within 50 A", "{0}"),
    ("limits-table", r"LIMITS ([\d.]+/[\d.]+) A, the tables give ([\d.]+/[\d.]+) A", "{1} A (discharge/charge)", "{0} A"),
    ("status-report", r"STATUS (.+); the records say (.+) \(\d+ of", "{1}", "{0}"),
    ("undervoltage", r"cell 6 true ([\d.]+) V", "cell 6 above 2.85 V", "{0} V"),
    ("soc-accuracy", r"no STATUS for (\d+) ms", "at most 650 ms between two STATUS", "{0} ms"),
    ("soc-accuracy", r"SoC ([\d.]+)% true ([\d.]+)%", "{1} % +-2 points", "{0} %"),
    ("balancing", r"cell 13 \(module 4\) bled for ([\d.]+) s", "at least 0.5 s in the rest window", "{0} s"),
)
FAULT_CHECKS = {"F4": ["comms-loss"], "F5": ["bad-record"], "F7": ["contactor-under-load", "status-report"],
                "F8": ["bad-record"], "F9": ["bad-record"], "F10": ["limits-table", "status-report"]}
FAULT_TEXT = {"F4": "the chain between n2 and n3 is broken", "F5": "an answer with a wrong CRC",
              "F7": "module 2 reports 4.200 V", "F8": "an answer is dropped", "F9": "module 2 misses a SNAPSHOT",
              "F10": "module 2 reports values next to a derating step"}
FAULT_LINE = re.compile(r"^FAULT (F\d+)(?: (\d+)mV)? (?:(start|end) )?t=(\d+)")


def failure_fields(check_id: str, detail: str) -> dict[str, Any]:
    """expected, actual and at (s) of a failure message, where it has them."""
    fields: dict[str, Any] = {"see": "The checks and scoring"}
    at = re.search(r"\bn[1-5] (\d+\.\d+)s\b", detail)
    if at:
        fields["at"] = [float(at.group(1))]
    for name, pattern, expected, actual in PAIRS:
        found = re.search(pattern, detail) if name == check_id else None
        if found:
            fields.update(expected=expected.format(*found.groups()), actual=actual.format(*found.groups()))
            break
    return fields


def fault_windows(logs: dict[int, list[Any]]) -> list[tuple[str, float, float, list[str], str]]:
    """The faults of this run from the trusted nodes' own FAULT lines (the participant gets these
    logs). A fault of one frame is drawn as the 100 ms slot it falls in."""
    open_at: dict[str, float] = {}
    out = []
    for log in (logs.get(unit, []) for unit in check_bms.CMUS):
        for event in log:
            found = FAULT_LINE.match(event.text or "")
            if not found:
                continue
            fault, value, edge, t = found[1], found[2], found[3], int(found[4]) / 1e6
            label = f"{fault} {value} mV" if value else fault
            if edge == "start":
                open_at[label] = t
                continue
            start = open_at.pop(label, t) if edge == "end" else t
            out.append((label, start, t if edge == "end" else t + 0.1, FAULT_CHECKS.get(fault, []), FAULT_TEXT.get(fault, "")))
    seen: dict[str, tuple[str, float, float, list[str], str]] = {}
    for row in sorted(out, key=lambda row: row[1]):
        seen.setdefault(row[0], row)  # both ends of a broken link log F4
    return list(seen.values())


def trusted_logs(dump: Path) -> list[completion.TrustedLog]:
    """How each trusted log ends: a line the node writes by the 10 ms physics tick, whatever the
    firmware does. The chain and the PDU link reach all five nodes."""
    end = {"within_s": 0.5, "unit_s": 0.01, "boot": r"C READY"}
    return [*(completion.TrustedLog(f"CMU n{unit}", dump / f"n{unit}.log", stamp=r"TRUTH tick=(\d+) ", **end)
              for unit in check_bms.CMUS),
            completion.TrustedLog("PDU n5", dump / "n5.log", stamp=r"PHYS tick=(\d+) ", **end)]


# What the untouched starter of each level passes (docker/Dockerfile, LAB_LEVEL); the image names its
# level in /workspace/level, outside the harness, which is the same at every level. `baseline:` in scenario.yaml repeats this.
STARTER_BASELINE = {
    1: ["run-completes", "chain-crc", "auto-address", "measure-rate", "snapshot-sync", "limits-rate", "precharge",
        "chain-utilization", "undervoltage", "balancing"],
    2: ["run-completes", "chain-crc", "undervoltage"],
    3: ["run-completes", "chain-crc", "limits-rate", "chain-utilization", "undervoltage"],
}


def image_level(path: Path = TOOLS.parent.parent / "level") -> int:
    return int(path.read_text()) if path.is_file() else 1


def add_check(results: Results, check_id: str, passed: bool | None, detail: str,
              evidence: list[str] | None = None) -> None:
    group, weight, title, hint = CHECKS[check_id]
    with contextlib.redirect_stdout(sys.stderr):
        results.check(check_id, title, passed, group=group, weight=weight, required=True,
                      detail=detail, hint=hint if passed is False else "", evidence=evidence or [],
                      **(failure_fields(check_id, detail) if passed is False else {}))


def check_table() -> list[dict[str, Any]]:
    return [{"id": completion.CHECK_ID, "title": completion.TITLE, "group": "robustness"},
            *({"id": i, "title": title, "group": group, "weight": weight}
              for i, (group, weight, title, _hint) in CHECKS.items())]


def stop_after(results: Results, stage: str, output: Path) -> int:
    """The run ended before the emulation: the checks are recorded as not run."""
    with contextlib.redirect_stdout(sys.stderr):
        return results.stop_after(stage, check_table(), output)


def judge_ending(results: Results, renode_run: Path, dump: Path, output: Path) -> int | None:
    """Did the emulated run come to its end? None: go on. Else the results are written (3 void, 1 the
    firmware ended it): a check that says "never" passes on a log that stops early.

    labkit.completion.judge is asked first, with the whole record (pace marks, busy shares, slices,
    processor budget, CPU abort): its verdict on a budget or busy stop is the grader's own."""
    record = json.loads(renode_run.read_text())
    facts = {name: record[field] for name, field in (
        ("renode_cpu_seconds", "cpu_seconds"), ("renode_cpu_budget", "cpu_budget_seconds"),
        ("renode_busy", "busy"), ("renode_busy_last", "busy_last"), ("renode_busy_limit", "busy_limit"),
        ("renode_slice_cpu", "slice_cpu"), ("renode_open_cpu", "open_cpu"), ("renode_slice_busy", "slice_busy"))
        if field in record}
    if facts:
        with contextlib.redirect_stdout(sys.stderr):
            results.run_info(**facts)
    ending = completion.judge(record, trusted_logs(dump),
                              planned_s=check_bms.RUN_SECONDS, participants=PARTICIPANTS)
    verdict = {"": "PASS", "firmware": "FAIL", "platform": "NOT JUDGED"}[ending.cause]
    print(f"{completion.CHECK_ID}: {verdict} {ending.text}")
    if ending.cause == "platform":
        print("INFRASTRUCTURE ERROR: " + ending.text)
    with contextlib.redirect_stdout(sys.stderr):
        return ending.stop(results, check_table(), output)


def declare_void(results: Results, text: str, t: float, events: list[str] | None = None) -> None:
    """The run says nothing about the firmware: say so on the log, in the timeline and in labkit."""
    print("INFRASTRUCTURE ERROR: " + text)
    with contextlib.redirect_stdout(sys.stderr):
        results.event(t, "validator", "infrastructure error: " + text, level="error")
        results.infrastructure_error(text, t=t, events=events or [])


def precharge_wait_event(results: Results, logs: dict[int, list[Any]]) -> dict[str, Any] | None:
    """Report the state 'precharge waiting for the first measurement' when the BMU asked
    for precharge (CONTACTORS 1 at 0.6 s) before its first measurement round (READ_ALL at
    about 1.0 s)."""
    reqs = check_bms.frames(logs.get(5, []), "RX", cmd=check_bms.PDU_CONTACTORS)
    reads = check_bms.frames(logs.get(1, []), "RX", "UP", cmd=check_bms.READ_ALL)
    pre = [(e.t_us or 0) for e, (_cmd, _addr, p) in reqs if len(p) == 1 and p[0] == 1]
    meas = sorted(e.t_us for e, (cmd, addr, _p) in reads if cmd == check_bms.READ_ALL and addr == 0 and e.t_us)
    if not pre or not meas or pre[0] >= meas[0]:
        return None
    t_pre, t_meas = pre[0], meas[0]
    results.event(t_pre / 1_000_000, "PDU",
                  f"precharge waiting for the first measurement (first BMU measurement at {t_meas / 1_000_000:.3f} s)")
    return {"precharge_waiting_for_first_measurement": True,
            "precharge_request_s": round(t_pre / 1_000_000, 3),
            "first_measurement_s": round(t_meas / 1_000_000, 3)}


def add_logs(results: Results, dump: Path, output: Path) -> None:
    results.log("BMU console (n0, not graded)", dump / "n0.log")
    for unit in range(1, 6):
        results.log(f"node n{unit}", dump / f"n{unit}.log")
    for name in ("renode.out", "renode.json", "bmu.build.log"):
        path = output / name
        if path.is_file():
            results.log(name, path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--phase-us", type=int, default=None, help="absent when the run ended before the draw")
    parser.add_argument("--seed", type=int, default=None, help="the seed the harness drew; the nodes must log the same")
    parser.add_argument("--dump", type=Path, default=Path("/tmp/vc/dump"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--build-log", type=Path, default=None)
    parser.add_argument("--build-failed", default="")
    parser.add_argument("--trusted-changed", type=Path, default=None, help="labkit.sandbox verify's list")
    parser.add_argument("--renode-run", type=Path, default=None, help="renode.json of labkit.resc run")
    parser.add_argument("--run-exit", type=int, default=0, help="exit code of run_bms.sh")
    parser.add_argument("--matrix", action="store_true", help="BMS_MATRIX=1: a mutant matrix or a repeated run")
    parser.add_argument("--refused", default="", help="why the harness did not start this run: void")
    args = parser.parse_args()

    if not 0 <= (args.phase_us or 0) <= 99_999:
        parser.error(f"BMS_PHASE_US must be 0..99999: {args.phase_us}")
    results = Results(SCENARIO_ID, SCENARIO_TITLE, variant="participant")
    # Checks the untouched starter passes; the report shows progress beyond them.
    if hasattr(results, "baseline"):
        results.baseline(STARTER_BASELINE[image_level()])
    if args.refused:
        declare_void(results, args.refused, 0.0)
        with contextlib.redirect_stdout(sys.stderr):
            results.not_judged(check_table(), "infrastructure error: " + args.refused)
            return results.write(args.output)
    results.run_info(matrix_only="")  # BMS_MATRIX only lets the seed be chosen; no check is judged differently
    if args.matrix:
        results.run_info(matrix=True)
        results.event(0.0, "harness", "BMS_MATRIX=1: the seed could be chosen, so this is no graded run")
    build_ok = not args.build_failed
    log_path = args.build_log if args.build_log and args.build_log.is_file() else None
    results.build(build_ok, log_path=log_path)
    results.run_info(labkit_version=labkit_version)
    if args.phase_us is not None:
        # Stimulus of the run (common/stimulus.py). The participant node n0 starts
        # BMS_PHASE_US after the trusted nodes' tick grid; 0 is the unchanged timeline.
        seed = args.seed or 0
        results.run_info(phase_us=args.phase_us, seed=seed)
        results.event(0.0, "phase",
                      f"participant n0 starts {args.phase_us} us after the trusted nodes' tick grid "
                      f"(repeat this run with BMS_MATRIX=1 BMS_SEED={seed} BMS_PHASE_US={args.phase_us})")

    if args.trusted_changed is not None:
        changed = args.trusted_changed.read_text(errors="replace").splitlines()
        with contextlib.redirect_stdout(sys.stderr):
            results.check("trusted-inputs", "The grader's own files are unchanged after your code was built", False,
                          group="security", detail=f"{len(changed)} trusted files differ: {'; '.join(changed[:5])}",
                          hint="Something that ran during your build changed files outside your firmware.")
        print(f"trusted-inputs: FAIL {len(changed)} trusted files differ")
        return stop_after(results, "comparison of the trusted files", args.output)
    if not build_ok:
        print(f"build: FAIL {args.build_failed}")
        results.run_info(build_error=args.build_failed)
        if log_path is not None:
            results.log("build log", log_path)
        return stop_after(results, "build", args.output)

    if args.renode_run is not None:
        add_logs(results, args.dump, args.output)
        code = judge_ending(results, args.renode_run, args.dump, args.output)
        if code is not None:
            return code
    logs: dict[int, list[Any]] = check_bms.load(args.dump)
    for label, start, end, ids, text in fault_windows(logs):
        results.window(label, start, end, checks=ids, detail=text)
    all_checks = (*check_bms.CHECKS, *check_bms.PHYSICS_CHECKS)
    precharge_info = None
    infra_detail = check_bms.run_problem(logs, run_exit=args.run_exit)
    if infra_detail is None and args.renode_run is None:
        infra_detail = "there is no record of how Renode ended"
    if infra_detail is None and args.seed is not None and check_bms.run_stimulus(logs)[0].seed != args.seed:
        infra_detail = f"the trusted nodes did not use seed {args.seed} of this run"
    if infra_detail is not None:
        declare_void(results, infra_detail, 0.0)
        for check_id, _fn in all_checks:
            print(f"{check_id}: {check_bms.verdict_label(None)} {infra_detail}")
        with contextlib.redirect_stdout(sys.stderr):
            results.not_judged(check_table(), "infrastructure error: " + infra_detail)
    else:
        try:
            state = check_bms.truth_state(logs)
        except Exception as exc:  # noqa: BLE001 - the validator's own error, never the firmware's
            infra_detail = f"the replay raised {type(exc).__name__}: {exc}"
            declare_void(results, infra_detail, 0.0)
        else:
            if state.get("infrastructure_error"):
                infra = state["infrastructure_error"]
                infra_detail = "replay differs from the logged TRUTH: " + check_bms.truth.format_infrastructure(infra)
                declare_void(results, infra_detail, float(infra["time_s"]), list(infra.get("last_events") or []))
        precharge_info = precharge_wait_event(results, logs)
        for check_id, fn in all_checks:
            passed, detail = check_bms.judge(fn, logs)
            print(f"{check_id}: {check_bms.verdict_label(passed)} {detail}")
            if passed is None and infra_detail is None:
                infra_detail = f"{check_id}: {detail}"
                declare_void(results, infra_detail, 0.0)
            evidence = check_bms.lines_around(args.dump, detail) if passed is False else []
            add_check(results, check_id, passed, detail, evidence)

    run_fields: dict[str, Any] = {"virtual_seconds": 41.0}
    if infra_detail is not None:
        run_fields["infrastructure_error"] = infra_detail
    if precharge_info:
        run_fields.update(precharge_info)
    results.run_info(**run_fields)
    if args.renode_run is None:
        add_logs(results, args.dump, args.output)
    with contextlib.redirect_stdout(sys.stderr):
        return results.write(args.output)


if __name__ == "__main__":
    raise SystemExit(main())
