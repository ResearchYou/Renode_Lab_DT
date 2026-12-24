#!/usr/bin/env python3
"""Write /workspace/output/results.json and report.html in labkit's format.

    lab_results.py --plc-report /workspace/harness/tools/plc_report.py \
        --dump /tmp/plc/dump --output /workspace/output --level full \
        [--build-log /tmp/plc/plc.build.log] [--build-failed REASON] \
        [--host-tests-ok yes|no] [--host-tests-detail TEXT]

The checks are the lines of trusted/tools/plc_report.py, with the ids, groups and weights of
spec section 8, plus the two build-group checks `native-tests` and `build`. Standard output
is the plc_report lines, or the `native-tests` and `build` lines when the build failed;
labkit's [PASS]/[FAIL] and LAB_RESULT lines go to stderr.
Exits 0 only when every check passed and the build did not fail, 1 when the firmware failed, and 3
when the run is void: the trusted side (a field node, Renode, this validator) failed, so no check
is judged. `--infrastructure-error TEXT` says that the platform failed before there was a run.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import sys
import traceback
from pathlib import Path
from typing import Any

sys.path.insert(0, "/opt/labkit")
from labkit import Results  # noqa: E402

SCENARIO_ID = "aqualine"
SCENARIO_TITLE = "AquaLine: Modbus RTU water treatment plant"

# spec section 8: id -> (group, weight, title)
CHECKS: dict[str, tuple[str, int, str]] = {
    "native-tests": ("build", 1, "Host tests of the frame layer pass"),
    "build": ("build", 1, "The PLC firmware builds"),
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
    "dose-response": ("functional", 2, "Dose rises >= 20 mL/h within 10 s of the 17 s demand step"),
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


# Report timeline: every scripted fault window with the ids of the checks that read it (P4).
FAULT_WINDOWS: list[tuple[float, str, str, str]] = [
    (1.0, "analyzer over-report", "analyzer reports 4.99, 3.80 and 4.99 mg/L, 1.0..5.8 s",
     "scada-mirror chlorine-band alarm-word dose-clamp dose-antiwindup"),
    (2.0, "level reads high", "LEVEL_MM 2201, 2.0..4.2 s", "alarm-word scada-mirror"),
    (5.0, "F1 corrupt reply", "first unit-1 reply after 5.0 s",
     "corrupt-frame-rejected crc-valid scada-mirror"),
    (9.0, "F2 analyzer silence", "9.0..12.0 s",
     "response-timeout offline-detected failsafe-dose poll-coverage poll-period alarm-word scada-mirror"),
    (13.0, "F6a VFD overtemp", "13.0..15.2 s while pump running",
     "alarm-word pump-overtemp level-band level-hysteresis scada-mirror"),
    (14.6, "turbidity at the limit", "exactly 4.00 NTU, 14.6..15.6 s: not a storm",
     "turbidity-interlock alarm-word"),
    (14.0, "F3 busy writes", "first 2 dose writes after 14.0 s",
     "busy-retry register-map scada-mirror"),
    (16.0, "invalid level", "LEVEL_MM 0, 16.0..17.0 s",
     "level-invalid-hold scada-mirror alarm-word level-band level-hysteresis"),
    (17.0, "analyzer under-report", "analyzer reports 0.20 mg/L, 17.0..20.0 s",
     "dose-response alarm-word scada-mirror chlorine-band"),
    (18.0, "F4 turbidity storm", "above 4.00 NTU from 17.1..18.6 s (drawn per run) to 21.5 s, exactly 2.00 NTU 21.8..24.4 s",
     "turbidity-interlock alarm-word level-band chlorine-band scada-mirror"),
    (21.2, "VFD fault 2", "FAULT_CODE 2 (not overtemp), 21.2..23.4 s", "alarm-word level-hysteresis"),
    (25.0, "F5 EMI burst", "first idle moment after 25.0 s",
     "noise-resync crc-valid frame-gap"),
    (25.0, "F2b analyzer silence", "replies silent 25.0..26.0 s, STATUS invalid 25.5..26.5 s",
     "interlock-invalid turbidity-interlock alarm-word scada-mirror chlorine-band offline-detected"),
    (27.0, "F6b VFD overtemp", "27.0..30.0 s",
     "alarm-word scada-mirror pump-cycling"),
    (27.4, "level reads low", "LEVEL_MM 799, 27.4..29.6 s", "alarm-word scada-mirror"),
]
LOG_ID = "logs"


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
    with contextlib.redirect_stdout(sys.stderr):
        results.check(check_id, known[2], passed, group=known[0], weight=known[1],
                      required=required, detail=detail)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--plc-report", type=Path, required=True)
    parser.add_argument("--dump", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--level", default="full")
    parser.add_argument("--host-tests-ok", choices=("yes", "no"), default="yes")
    parser.add_argument("--host-tests-detail", default="")
    parser.add_argument("--build-failed", default="")
    parser.add_argument("--infrastructure-error", default="")
    parser.add_argument("--build-log", type=Path, default=None)
    parser.add_argument("--phase-ms", type=int, default=0)
    parser.add_argument("--level0-mm", type=int, default=1500)
    parser.add_argument("--storm-ms", type=int, default=18_100)
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args()

    results = Results(SCENARIO_ID, SCENARIO_TITLE, variant=args.level)
    scenario = scenario_level()
    if hasattr(results, "baseline"):
        results.baseline(STARTER_BASELINE if scenario == 1 else LEVEL2_BASELINE)
    results.run_info(scenario_level=scenario, level=args.level, phase_ms=args.phase_ms, level0_mm=args.level0_mm, storm_ms=args.storm_ms)
    if args.seed is not None:
        results.run_info(seed=args.seed)
    results.event(0.0, "phase", f"plant starts {args.phase_ms} ms after the PLC with {args.level0_mm} mm in the tank; "
                  f"the storm passes 4.00 NTU at {args.storm_ms / 1000:.1f} s (replay with AQL_PHASE_MS={args.phase_ms} "
                  f"AQL_LEVEL0_MM={args.level0_mm} AQL_STORM_MS={args.storm_ms})")
    platform_failed = bool(args.infrastructure_error)
    build_ok = not args.build_failed
    log_path = args.build_log if args.build_log and args.build_log.is_file() else None
    results.build(build_ok, log_path=log_path)

    host_ok = args.host_tests_ok == "yes"
    host_detail = args.host_tests_detail or (
        "trusted frame-layer test (native_test/test_modbus.c) passed" if host_ok
        else "trusted frame-layer test failed")
    if platform_failed:
        print(f"VOID platform                {args.infrastructure_error}")
        results.infrastructure_error(args.infrastructure_error)
    else:
        add_check(results, "native-tests", host_ok, host_detail)
    if platform_failed:
        pass
    elif not build_ok:
        # No Renode run when the build or the trusted native tests failed: the graded run still
        # names the failed build checks on stdout, like every other check line.
        print(line("native-tests", host_ok, host_detail))
        print(line("build", False, args.build_failed))
        add_check(results, "build", False, args.build_failed)
        results.run_info(build_error=args.build_failed)
    else:
        add_check(results, "build", True, "PLC Zephyr ELF built")
        judge(results, args.plc_report, args.dump)

    if not build_ok or platform_failed:
        for name in ("plc.build.log", "field_node.build.log", "renode.err"):
            path = args.output / name
            if path.is_file():
                results.log(name, path)
    else:
        results.log("PLC console (n0, not graded)", args.dump / "n0.log")
        for unit in range(1, 6):
            results.log(f"field node n{unit}", args.dump / f"n{unit}.log")
        for name in ("renode.out", "renode.err", "plc.build.log"):
            path = args.output / name
            if path.is_file():
                results.log(name, path)
    host_log = args.output / "host_tests.log"
    if host_log.is_file():
        results.log("host tests", host_log)
    for t, source, window, checks in FAULT_WINDOWS:
        results.event(t, source, f"{window}; checks: {checks}")
    # Written to stderr so the stdout of the run is exactly the plc_report lines.
    with contextlib.redirect_stdout(sys.stderr):
        return results.write(args.output)


if __name__ == "__main__":
    raise SystemExit(main())
