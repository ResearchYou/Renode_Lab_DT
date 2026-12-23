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
Exits 0 only when every check passed and the build did not fail.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import sys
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
    "hmi-heartbeat": ("functional", 1, "The HMI heartbeat advances once per second +- 200 ms"),
    "scada-mirror": ("functional", 2, "The HMI mirror agrees with plant truth in >= 90% of samples"),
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
}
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


def parse_line(text: str) -> tuple[str, bool, str]:
    status, _, rest = text.partition(" ")
    check_id, _, detail = rest.partition(" ")
    return check_id, status == "PASS", detail.strip()


def add_check(results: Results, check_id: str, passed: bool, detail: str,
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
    parser.add_argument("--build-log", type=Path, default=None)
    args = parser.parse_args()

    results = Results(SCENARIO_ID, SCENARIO_TITLE, variant=args.level)
    results.run_info(level=args.level)
    build_ok = not args.build_failed
    log_path = args.build_log if args.build_log and args.build_log.is_file() else None
    results.build(build_ok, log_path=log_path)

    host_ok = args.host_tests_ok == "yes"
    host_detail = args.host_tests_detail or (
        "trusted frame-layer test (native_test/test_modbus.c) passed" if host_ok
        else "trusted frame-layer test failed")
    add_check(results, "native-tests", host_ok, host_detail)
    if not build_ok:
        # No Renode run when the build or the trusted native tests failed: the graded run still
        # names the failed build checks on stdout, like every other check line.
        print(line("native-tests", host_ok, host_detail))
        print(line("build", False, args.build_failed))
        add_check(results, "build", False, args.build_failed)
        results.run_info(build_error=args.build_failed)
    else:
        add_check(results, "build", True, "PLC Zephyr ELF built")
        module = load_plc_report(args.plc_report)
        lines = module.report(args.dump)
        print("\n".join(lines))
        for text in lines:
            check_id, passed, detail = parse_line(text)
            add_check(results, check_id, passed, detail, required=check_id != LOG_ID)

    if not build_ok:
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
    # Written to stderr so the stdout of the run is exactly the plc_report lines.
    with contextlib.redirect_stdout(sys.stderr):
        return results.write(args.output)


if __name__ == "__main__":
    raise SystemExit(main())