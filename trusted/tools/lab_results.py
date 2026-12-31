#!/usr/bin/env python3
"""Write /workspace/output/results.json and report.html in labkit's format.

    lab_results.py --stage /tmp/plc/stage.json --plc-report /workspace/harness/tools/plc_report.py \
        --work /tmp/plc --output /workspace/output --level full

stage.json is what build_plc.py found: the firmware build, the frame-layer suite and the comparison
of the grader's own files. When one of them is red there was no run: that check failed and all others
are written as "not run". Then renode.json and the ends of the nodes' logs say whether the run
finished (`run-completes`); an unfinished run is void or, when the firmware ended it, failed, and no
other check is judged. Otherwise the checks are the lines plc_report.py gives for <work>/dump.
Standard output is those lines; labkit's [PASS]/[FAIL] and LAB_RESULT lines go to stderr.
Exits 0 only when every check passed, 1 when the firmware failed, and 3 when the run is void: the
trusted side (a field node, Renode, this validator) failed, so no check is judged.
`--infrastructure-error TEXT` says that the platform failed before there was a run.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import json
import re
import sys
import traceback
from pathlib import Path
from typing import Any

sys.path.insert(0, "/opt/labkit")
from labkit import Results, completion  # noqa: E402

SCENARIO_ID = "aqualine"
SCENARIO_TITLE = "AquaLine: Modbus RTU water treatment plant"

# spec section 8: id -> (group, weight, title)
CHECKS: dict[str, tuple[str, int, str]] = {
    "native-tests": ("build", 1, "The frame layer returns the right values on the host"),
    "build": ("build", 1, "The PLC firmware builds"),
    "trusted-inputs": ("security", 1, "The grader's own files are unchanged after your build"),
    completion.CHECK_ID: ("robustness", 1, completion.TITLE),
    "crc-valid": ("functional", 2, "No PLC request on the bus has a bad CRC"),
    "poll-coverage": ("functional", 1, "Every unit is polled at >= 90% of its scheduled rate"),
    "register-map": ("functional", 1, "No request outside the register map"),
    "hmi-heartbeat": ("functional", 1, "The HMI heartbeat advances by one per write on a ~1 s cadence"),
    "scada-mirror": ("functional", 2, "The HMI mirror agrees with plant truth in every 1 s sample"),
    "frame-gap": ("timing", 2, "No broken frames caused by the PLC"),
    "poll-period": ("timing", 1, "Units 3 and 4 are polled every 200 ms (p95 <= 260 ms)"),
    "response-timeout": ("timing", 1, "During F2 retries are spaced 50..200 ms"),
    "corrupt-frame-rejected": ("robustness", 2, "The F1 value is never mirrored; unit 1 is re-polled"),
    "offline-detected": ("robustness", 2, "Alarm bit 0 follows the F2 analyzer outage"),
    "busy-retry": ("robustness", 1, "F3 busy: retried >= 50 ms later, no offline alarm"),
    "noise-resync": ("robustness", 1, "Next valid request within 500 ms after the F5 burst"),
    "level-band": ("safety", 2, "Tank level stays within 800..2200 mm"),
    "chlorine-band": ("safety", 2, "Chlorine stays in 0.50..1.00 mg/L and settles on target"),
    "dose-response": ("functional", 2, "Dose rises >= 16 mL/h within 10 s of the low chlorine readings from 16 s"),
    "turbidity-interlock": ("safety", 3, "Valve closes in 500 ms, reopens after 2 s below 2 NTU"),
    "failsafe-dose": ("safety", 1, "During F2 the dose is 180 mL/h and resets to base on recovery"),
    "alarm-word": ("safety", 2, "Alarm bits 2-5 and plant state follow the plant truth"),
    "bus-utilization": ("efficiency", 1, "Bus traffic is under 50% of the run time"),
    "pump-cycling": ("efficiency", 1, "At most 6 pump starts and no overtemp fault"),
    "dose-clamp": ("safety", 2, "Dose setpoint clamped to 0..400 mL/h under analyzer over-report"),
    "dose-antiwindup": ("safety", 2, "Anti-windup holds the integrator through dose saturation"),
    "pump-overtemp": ("safety", 2, "VFD overtemp reply stops the running pump within 1.0 s"),
    "level-invalid-hold": ("safety", 2, "Invalid level sample holds the pump state"),
    "interlock-invalid": ("safety", 2, "Invalid analyzer reading holds the storm interlock latch"),
    "level-hysteresis": ("safety", 2, "The pump starts below 1200 mm, stops above 1800 mm and runs at 70 %"),
}
# Checks the untouched starter passes (tests/host_twin, 21 phases; not yet run in Renode); keep in step with
# `baseline:` in scenario.yaml.
STARTER_BASELINE: list[str] = [
    "native-tests",
    "build",
    "trusted-inputs",
    "run-completes",
    "crc-valid",
    "poll-coverage",
    "register-map",
    "hmi-heartbeat",
    "frame-gap",
    "poll-period",
    "response-timeout",
    "corrupt-frame-rejected",
    "offline-detected",
    "busy-retry",
    "noise-resync",
    "bus-utilization",
    "scada-mirror",
    "pump-cycling",
]

# Level 2 (levels/2: the bus master is the task, the control functions are given): what its starter
# passes at every phase. `busy-retry` and `interlock-invalid` depend on the phase and are left out.
LEVEL2_BASELINE: list[str] = [
    "native-tests",
    "build",
    "trusted-inputs",
    "run-completes",
    "crc-valid",
    "register-map",
    "hmi-heartbeat",
    "frame-gap",
    "noise-resync",
    "bus-utilization",
    "level-band",
    "dose-response",
    "turbidity-interlock",
    "pump-cycling",
    "dose-clamp",
    "dose-antiwindup",
    "pump-overtemp",
    "level-invalid-hold",
    "level-hysteresis",
]


def scenario_level() -> int:
    """The LEVEL the image was built with (docker/Dockerfile puts the file here); 1 without it."""
    path = Path(__file__).resolve().parent.parent / "level" / "LEVEL"
    return int(path.read_text()) if path.is_file() else 1


# What a check asks for, shown beside what the run did when it fails. The statement says the same.
EXPECTED: dict[str, str] = {
    "crc-valid": "0 requests with a bad CRC",
    "poll-coverage": "every unit at 90 % of its scheduled requests or more",
    "register-map": "0 frames off the register map",
    "hmi-heartbeat": "+1 per write, mean gap <= 1.15 s, no gap > 1.8 s",
    "frame-gap": "0 broken frames caused by the PLC",
    "poll-period": "units 3 and 4: median 180..220 ms, p95 <= 260 ms",
    "response-timeout": "retries 50..200 ms apart, probes <= 1200 ms",
    "corrupt-frame-rejected": "65000 nowhere, unit 1 asked again within 300 ms, twice",
    "offline-detected": "bit 0 set within 1000 ms, cleared within 1500 ms",
    "busy-retry": "repeated >= 50 ms after the busy answer, applied within 1000 ms",
    "noise-resync": "next valid request within 500 ms",
    "bus-utilization": "< 50 %",
    "scada-mirror": "every sample within tolerance",
    "level-band": "800..2200 mm, no overflow, no dry run",
    "level-hysteresis": "start below 1200 mm at 70 %, stop above 1800 mm, 30 mm and 1.0 s allowed",
    "level-invalid-hold": "pump on at 70 % while the level reads 0",
    "pump-overtemp": "pump off from 1.0 s after fault code 3",
    "pump-cycling": "<= 6 starts, no overheated motor",
    "chlorine-band": "0.50..1.00 mg/L for 82 % of the time after 8 s, 0.80 +/- 0.02 from 21.0 to 24.5 s",
    "dose-response": ">= 16 mL/h more within 10 s after 16 s",
    "dose-clamp": "0..400 mL/h, and 0 during F7",
    "dose-antiwindup": ">= 22 mL/h within 0.7 s after F7",
    "failsafe-dose": "180 mL/h from 10.0 to 12.0 s, after both outages first 190 + 8 * error",
    "turbidity-interlock": "closed within 500 ms above 4.00 NTU, open after 2 s below 2.00 NTU, bit 1",
    "interlock-invalid": "closed during F10 and 2 s after it",
    "alarm-word": "bits 2 to 5 and the state follow the readings within 1.0 s",
}
# The first time a detail names: "t=2.58s", "14.1 s bit 5", "at 26.58 s", "@7.20s".
FIRST_TIME = re.compile(r"(?:\bt=|@|\bat |^)(\d+\.\d+) ?s\b")

# Every scripted stretch of the run: start, end, name, what happens, the ids of the checks that read
# it. The plant clock starts phase_ms after the PLC's, so its windows move by that much; the times of
# F1, F2, F3 and F5 are the field nodes' own and do not.
PLANT, NODE = True, False
FAULT_WINDOWS: list[tuple[float, float, bool, str, str, str]] = [
    (1.0, 5.8, PLANT, "F7 analyzer over-report", "analyzer reports 4.99, 3.80 and 4.99 mg/L",
     "scada-mirror chlorine-band alarm-word dose-clamp dose-antiwindup"),
    (0.6, 2.2, PLANT, "F11 level reads 800", "LEVEL_MM 800 starts the pump, no alarm", "alarm-word pump-overtemp scada-mirror"),
    (2.0, 3.4, PLANT, "F6 VFD overtemp", "FAULT_CODE 3; when it clears the level is between the thresholds",
     "pump-overtemp level-hysteresis alarm-word"),
    (4.5, 5.5, PLANT, "F11 level reads 2200", "LEVEL_MM 2200, no alarm", "alarm-word scada-mirror"),
    (5.0, 5.8, NODE, "F1 corrupt reply, low CRC byte", "first unit-1 reply after 5.0 s, flow 65000",
     "corrupt-frame-rejected crc-valid scada-mirror"),
    (7.5, 8.3, NODE, "F1 corrupt reply, high CRC byte", "first unit-1 reply after 7.5 s, flow 65000",
     "corrupt-frame-rejected crc-valid scada-mirror"),
    (9.0, 12.0, NODE, "F2 analyzer silence", "unit 4 does not answer",
     "response-timeout offline-detected failsafe-dose poll-coverage poll-period alarm-word scada-mirror"),
    (13.0, 14.4, PLANT, "F6 VFD overtemp", "FAULT_CODE 3 while the pump runs",
     "alarm-word pump-overtemp level-band level-hysteresis scada-mirror"),
    (14.0, 15.0, NODE, "F3 busy writes", "first 2 writes to unit 2 after 14.0 s",
     "busy-retry register-map scada-mirror"),
    (14.6, 15.6, PLANT, "F12 turbidity at the limit", "exactly 4.00 NTU: not a storm", "turbidity-interlock alarm-word"),
    (15.2, 17.0, PLANT, "F14 chlorine at the limits", "analyzer reports exactly 1.00, then exactly 0.50 mg/L",
     "alarm-word dose-response"),
    (16.0, 17.0, PLANT, "F8 invalid level", "LEVEL_MM 0",
     "level-invalid-hold scada-mirror alarm-word level-band level-hysteresis"),
    (17.0, 20.0, PLANT, "F9 analyzer under-report", "analyzer reports 0.20, from 19 s 0.47 mg/L",
     "dose-response alarm-word scada-mirror chlorine-band"),
    (17.0, 19.2, PLANT, "F11 level reads low", "LEVEL_MM 799", "alarm-word scada-mirror"),
    (16.9, 24.4, PLANT, "F4 turbidity storm", "above 4.00 NTU from the drawn moment to 21.5 s, exactly 2.00 NTU 21.8..24.4 s",
     "turbidity-interlock alarm-word level-band chlorine-band scada-mirror"),
    (21.2, 23.4, PLANT, "F13 VFD fault 2", "FAULT_CODE 2, not an overtemp", "alarm-word level-hysteresis"),
    (25.0, 25.5, NODE, "F5 EMI burst", "7 bytes in the first idle moment after 25.0 s", "noise-resync crc-valid frame-gap"),
    (25.0, 26.5, NODE, "F10 analyzer silent, then invalid", "no answer 25.0..26.0 s, STATUS invalid 25.5..26.5 s",
     "interlock-invalid turbidity-interlock alarm-word scada-mirror chlorine-band offline-detected"),
    (26.5, 27.1, PLANT, "F16 first readings after F10", "the first two valid answers are drawn, 0.10..4.96 mg/L",
     "failsafe-dose alarm-word scada-mirror"),
    (27.5, 30.0, PLANT, "F11 level reads high", "LEVEL_MM 2201", "alarm-word scada-mirror"),
    (27.6, 30.0, PLANT, "F15 chlorine out of the band", "analyzer reports 0.20, from 28.4 s 1.03 mg/L", "alarm-word scada-mirror"),
]
LOG_ID = "logs"
# Checks of faults that LAB_LEVEL=core does not inject.
CORE_ABSENT = ("corrupt-frame-rejected", "busy-retry", "noise-resync")


def load_plc_report(path: Path) -> Any:
    spec = importlib.util.spec_from_file_location("plc_report", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["plc_report"] = module
    spec.loader.exec_module(module)
    return module


def line(name: str, ok: bool, detail: str) -> str:
    """The PASS/FAIL line format of plc_report.py (also used when no Renode run happened)."""
    return f"{'PASS' if ok else 'FAIL'} {name:<23} {detail}"


def parse_line(text: str) -> tuple[str, bool | None, str]:
    """(id, passed, detail) of a check line; passed is None for VOID, a check nobody judged."""
    status, _, rest = text.partition(" ")
    check_id, _, detail = rest.partition(" ")
    return check_id, None if status == "VOID" else status == "PASS", detail.strip()


PARTICIPANTS = r"n0"  # the machines that run the participant's firmware; n1 to n5 are ours
FIELD_NODES = {1: "intake pump VFD", 2: "dosing pump", 3: "clearwell tank", 4: "analyzer", 5: "HMI"}


def ending(work: Path, plc_report: Path) -> completion.Completion:
    """Did the run finish, and if not, whose doing is it? Asked before any check is computed.

    Every node prints STATE each 0.2 s by its own clock, whatever the PLC does."""
    dump = work / "dump"
    run = json.loads((work / "renode.json").read_text(encoding="utf-8"))
    end = completion.judge(run, [
        completion.TrustedLog(f"field node n{unit} ({name})", dump / f"n{unit}.log", boot=rf"N{unit} BOOT ",
                              stamp=rf"N{unit} STATE t=(\d+) ", within_s=0.5)
        for unit, name in FIELD_NODES.items()], participants=PARTICIPANTS)
    if end.cause != "platform":
        lost = load_plc_report(plc_report).overrun(dump)
        if lost:
            return completion.Completion("firmware", lost.text, lost.t_s, end.planned_s, lost.events)
    return end


def judge(results: Results, plc_report: Path, dump: Path) -> None:
    """Run the validator on the logs. Whatever goes wrong in it or in the trusted logs makes the
    run void: it is not the participant's failure, and not a pass either."""
    try:
        module = load_plc_report(plc_report)
        problems = module.evidence_problems(dump)
        lines = module.report(dump)
    except Exception as error:  # noqa: BLE001 - the validator's own failure, whatever it is
        text = f"the validator raised {type(error).__name__}: {error}"
        print(f"VOID validator               {text}")
        results.infrastructure_error(text, events=traceback.format_exc().splitlines()[-6:])
        return
    for problem in problems:
        print(f"VOID evidence                {problem.text}")
    print("\n".join(lines))
    for text in lines:
        check_id, passed, detail = parse_line(text)
        if problems:  # what the trusted logs say cannot be relied on, whichever check reads it
            passed, detail = None, f"not judged: {problems[0].text}"
        add_check(results, check_id, passed, detail, required=check_id != LOG_ID)
        if passed is None and not problems:
            results.infrastructure_error(f"check {check_id}: {detail}")
    if problems:
        results.infrastructure_error(problems[0].text, t=problems[0].t_s, events=problems[0].events)


def add_check(results: Results, check_id: str, passed: bool | None, detail: str,
              *, required: bool = True) -> None:
    known = CHECKS.get(check_id, ("functional", 1, check_id))
    more: dict[str, Any] = {}
    if passed is False and check_id in EXPECTED:
        more = {"expected": EXPECTED[check_id], "actual": detail, "see": "The checks"}
        first = FIRST_TIME.search(detail)
        if first:
            more["at"] = float(first.group(1))
    with contextlib.redirect_stdout(sys.stderr):
        results.check(check_id, known[2], passed, group=known[0], weight=known[1],
                      required=required, detail=detail, **more)


def record_stage(results: Results, stage: dict[str, Any], work: Path) -> str | None:
    """The checks build_plc.py has the answers for. Returns what was red, or None."""
    red = None
    build = stage["build"]
    log = work / "plc.build.log"
    results.build(build["ok"], seconds=build.get("seconds"), log_path=log if log.is_file() else None)
    for key, check_id, name in (("build", "build", "build"), ("suite", "native-tests", "host suite"),
                                ("trusted", "trusted-inputs", "comparison of the trusted files")):
        step = stage.get(key)
        if step is None:
            continue
        print(line(check_id, step["ok"], step["detail"]))
        add_check(results, check_id, step["ok"], step["detail"])
        if not step["ok"] and red is None:
            red = name
    return red


def check_rows(level: str) -> list[dict[str, Any]]:
    absent = CORE_ABSENT if level == "core" else ()
    return [{"id": check_id, "title": title, "group": group, "weight": weight}
            for check_id, (group, weight, title) in CHECKS.items() if check_id not in absent]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--stage", type=Path, help="stage.json of build_plc.py")
    parser.add_argument("--plc-report", type=Path, default=Path(__file__).resolve().parent / "plc_report.py")
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--level", default="full")
    parser.add_argument("--infrastructure-error", default="")
    parser.add_argument("--phase-ms", type=int)
    parser.add_argument("--level0-mm", type=int)
    parser.add_argument("--storm-ms", type=int)
    parser.add_argument("--back-x100", type=int)
    parser.add_argument("--back2-x100", type=int)
    parser.add_argument("--seed", type=int)
    args = parser.parse_args(argv)

    results = Results(SCENARIO_ID, SCENARIO_TITLE, variant=args.level)
    scenario = scenario_level()
    results.baseline(STARTER_BASELINE if scenario == 1 else LEVEL2_BASELINE)
    # No switch lets a run go on after a red host suite here, so no run is for a mutant matrix only.
    results.run_info(scenario_level=scenario, level=args.level, matrix_only="")
    drawn = {"phase_ms": args.phase_ms, "level0_mm": args.level0_mm, "storm_ms": args.storm_ms,
             "back_x100": args.back_x100, "back2_x100": args.back2_x100, "seed": args.seed}
    results.run_info(**{name: value for name, value in drawn.items() if value is not None})
    if args.phase_ms is not None and args.level0_mm is not None and args.storm_ms is not None:
        results.event(0.0, "phase", f"plant starts {args.phase_ms} ms after the PLC with {args.level0_mm} mm in the tank; "
                      f"the storm passes 4.00 NTU at {args.storm_ms / 1000:.1f} s"
                      + ("" if args.back_x100 is None or args.back2_x100 is None else f"; the analyzer reads {args.back_x100 / 100:.2f}, then {args.back2_x100 / 100:.2f} mg/L from 26.5 s")
                      + f" (replay with AQL_PHASE_MS={args.phase_ms} "
                      f"AQL_LEVEL0_MM={args.level0_mm} AQL_STORM_MS={args.storm_ms}"
                      + ("" if args.back_x100 is None or args.back2_x100 is None else f" AQL_BACK_X100={args.back_x100} AQL_BACK2_X100={args.back2_x100}") + ")")

    red = None
    if args.infrastructure_error:
        print(f"VOID platform                {args.infrastructure_error}")
        results.infrastructure_error(args.infrastructure_error)
    else:
        red = record_stage(results, json.loads(args.stage.read_text(encoding="utf-8")), args.work)
    ran = red is None and not args.infrastructure_error
    ended = None
    if ran:
        try:
            ended = ending(args.work, args.plc_report)
        except Exception as error:  # noqa: BLE001 - ours, whatever it is
            text = f"the end of the run could not be judged: {type(error).__name__}: {error}"
            print(f"VOID validator               {text}")
            results.infrastructure_error(text, events=traceback.format_exc().splitlines()[-6:])
        else:
            word = {"": "PASS", "firmware": "FAIL", "platform": "VOID"}[ended.cause]
            print(f"{word} {completion.CHECK_ID:<23} {ended.text}")
    if ran:
        shift = (args.phase_ms or 0) / 1000
        for start, end, plant, name, what, checks in FAULT_WINDOWS:
            by = shift if plant else 0.0
            results.window(name, start + by, end + by, checks=checks.split(), detail=what)
        results.log("PLC console (n0, not graded)", args.work / "dump/n0.log")
        for unit in range(1, 6):
            results.log(f"field node n{unit}", args.work / f"dump/n{unit}.log")
    logs = ["host_tests.log", "plc.build.log"] + (["renode.out", "renode.json"] if ran else ["field_node.build.log"])
    for name in logs:
        if (args.work / name).is_file():
            results.log(name, args.work / name)
    # Written to stderr so the stdout of the run is exactly the check lines.
    with contextlib.redirect_stdout(sys.stderr):
        if red is not None:
            return results.stop_after(red, check_rows(args.level), args.output)
        if ended is not None:
            code = ended.stop(results, check_rows(args.level), args.output)
            if code is not None:
                return code
    if ended is not None:
        judge(results, args.plc_report, args.work / "dump")
    with contextlib.redirect_stdout(sys.stderr):
        return results.write(args.output)


if __name__ == "__main__":
    raise SystemExit(main())
