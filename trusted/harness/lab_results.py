#!/usr/bin/env python3
"""Write /workspace/output/results.json and report.html in labkit's format.

    lab_results.py --dump /tmp/halo/dump --output /workspace/output --level 2 \
        [--build-log /workspace/output/build.log] [--build-failed REASON] \
        [--infra-error REASON] [--run /tmp/halo/run.json]

Asks trusted/tools/run_end.py (labkit.completion) whether the run in --run came to its end, then
reads the BC evidence log in --dump (bc-evidence.log), runs trusted/tools/halo_check.py on it
(the section 7 checks with their weights, ordered as section 7) and adds the build gate and
the report extras: HK latency series with the plan windows shaded, per-window latency stats,
telemetry latency, and the FC console (the participant's own trace view is not parsed here).
labkit's LAB_RESULT line goes to stdout. Exits 0 only when every check passed and the build
did not fail, 1 when the firmware failed or ended the run early (`run-completes`; nothing else is
judged then), and 3 when the run is void: the bench or the validator failed (run_end.py,
halo_check.void_reason, --infra-error, or an exception in a check), so no check is judged and the
participant should run again.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import os
import re
import sys
import traceback
from pathlib import Path
from typing import Any

sys.path.insert(0, os.environ.get("LABKIT_DIR", "/opt/labkit"))
from labkit import Results  # noqa: E402

TOOLS = Path(__file__).resolve().parent.parent / "tools"
COMMON = Path(__file__).resolve().parent.parent / "common"

SCENARIO_ID = "halo"
SCENARIO_TITLE = "HALO-7 flight computer: real-time clinic"
RUN_CHECK = ("run-completes", 1, "robustness", "The simulation runs to the end of its plan")
BUILD_CHECK = ("build", "build", 1, "The flight-computer firmware builds")
LOG_ID = "logs"

# Checks the untouched starter passes per level, `baseline:` in scenario.yaml: all but the ones in
# the `starter` rows of trusted/mutations/EXPECTED.
STARTER_BASELINE = {
    1: ["build", "run-completes", "boot", "hk-consistent", "meteo-fresh", "science", "uplink",
        "dump-log", "no-safe-mode", "trace"],
    2: ["build", "run-completes", "boot", "hk-consistent", "meteo-fresh", "trace"],
}


def _load_tool(directory: Path, name: str, alias: str) -> Any:
    spec = importlib.util.spec_from_file_location(alias, directory / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {name}.py from {directory}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[alias] = module
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))
    spec.loader.exec_module(module)
    return module


def read_prj_level(path: Path) -> int | None:
    """Return CONFIG_HALO_LEVEL from a prj.conf, ignoring commented lines."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    match = re.search(r"^CONFIG_HALO_LEVEL\s*=\s*(\d+)", text, re.MULTILINE)
    return int(match.group(1)) if match else None


def latency_stats(lats: list[int]) -> dict[str, float]:
    """p50, p99 (nearest rank, as halo_check.py) and max in ms; zeros for no samples."""
    if not lats:
        return {"p50_ms": 0.0, "p99_ms": 0.0, "max_ms": 0.0}
    ordered = sorted(lats)
    n = len(ordered)
    p50 = ordered[-(-50 * n // 100) - 1]
    p99 = ordered[-(-99 * n // 100) - 1]
    return {"p50_ms": p50 / 1000.0, "p99_ms": p99 / 1000.0, "max_ms": ordered[-1] / 1000.0}


def hk_latency_series(halo_check: Any, text: str) -> list[tuple[float, float]]:
    log = halo_check.parse_log(text)
    points: list[tuple[float, float]] = []
    for frame in sorted(log.hk):
        for rec in log.hk[frame]:
            if "lat" in rec:
                points.append((rec["t_us"] / 1_000_000.0, rec["lat"] / 1000.0))
    points.sort()
    return points


def telemetry_series(halo_check: Any, text: str) -> list[tuple[float, float]]:
    log = halo_check.parse_log(text)
    return [(rec["t_us"] / 1_000_000.0, rec["lat"] / 1000.0)
            for rec in sorted(log.sci_out, key=lambda r: r["t_us"]) if "lat" in rec]


def science_size_series(halo_check: Any, text: str) -> list[tuple[float, float]]:
    log = halo_check.parse_log(text)
    return [(float(rec["block"]), 100.0 * rec["bytes"] * 8 / (halo_check.halo_ref.BLOCK_SAMPLES * halo_check.RAW_BITS_PER_SAMPLE))
            for rec in sorted(log.sci_out, key=lambda r: r["block"]) if "bytes" in rec]


def plan_events(level: int) -> list[tuple[float, str]]:
    if level == 1:
        return [(0.5, "nominal"), (2.0, "science"), (3.0, "CAL"), (3.5, "CAL"), (4.0, "CAL"),
                (6.5, "command script (160)"), (8.0, "science pass 2"), (9.5, "TRACE"), (10.0, "end")]
    return [(0.5, "nominal"), (2.0, "science"), (3.0, "CAL"), (3.5, "CAL"), (4.0, "CAL"),
            (6.5, "command script (160)"), (7.0, "DUMP_LOG"), (8.0, "science pass 2, CAL at 8.5 s, "
            "DUMP_LOG at 8.6 s"), (9.5, "TRACE"), (10.0, "end")]


def window_bands(level: int) -> list[dict[str, Any]]:
    bands: list[dict[str, Any]] = [
        {"kind": "window", "name": "science pass", "x0": 2.0, "x1": 6.0},
        {"kind": "window", "name": "CAL", "x0": 3.0, "x1": 3.06},
        {"kind": "window", "name": "CAL", "x0": 3.5, "x1": 3.56},
        {"kind": "window", "name": "CAL", "x0": 4.0, "x1": 4.06},
        {"kind": "window", "name": "command script", "x0": 6.5, "x1": 6.6},
    ]
    if level == 2:
        bands += [
            {"kind": "window", "name": "DUMP_LOG", "x0": 7.0, "x1": 7.12},
            {"kind": "window", "name": "science pass 2", "x0": 8.0, "x1": 8.6},
            {"kind": "window", "name": "CAL", "x0": 8.5, "x1": 8.56},
            {"kind": "window", "name": "DUMP_LOG", "x0": 8.6, "x1": 8.72},
        ]
    else:
        bands.append({"kind": "window", "name": "science pass 2", "x0": 8.0, "x1": 8.6})
    bands += [
        {"kind": "limit", "name": "p99 limit 1.4 ms", "y": 1.4},
        {"kind": "limit", "name": "deadline 2.0 ms", "y": 2.0},
    ]
    return bands


def add_check(results: Results, check_id: str, group: str, weight: int, title: str,
              passed: bool | None, detail: str, *, required: bool = True) -> None:
    with contextlib.redirect_stdout(sys.stderr):
        results.check(check_id, title, passed, group=group, weight=weight, required=required,
                      detail=detail)


def write_void(results: Results, reason: str, output: Path, checks: list[Any]) -> int:
    """Every check not judged, the reason in the report, exit code 3."""
    print(f"VOID: {reason}. This says nothing about your firmware; run again.")
    for cid, weight, group, title in checks:
        add_check(results, cid, group, weight, title, None, "not judged: the run is void")
    results.infrastructure_error(reason)
    with contextlib.redirect_stdout(sys.stderr):
        return results.write(output)


def add_run_extras(results: Results, halo_check: Any, hk_windows: Any, text: str, dump: Path,
                   fc_console: Path, level: int) -> None:
    # The phase is run info (stored by main), never a check input.
    """Report extras of section 7: latency views, per-window stats, telemetry, FC console."""
    series = hk_latency_series(halo_check, text)
    if series:
        results.series("hk_latency", "HK latency over time", series, x_label="virtual time (s)",
                       y_label="latency (ms)", bands=window_bands(level))
        stats = latency_stats([int(round(y * 1000)) for _, y in series])
        results.metric("hk_latency_p50_ms", stats["p50_ms"], unit="ms", group="timing")
        results.metric("hk_latency_p99_ms", stats["p99_ms"], unit="ms", group="timing",
                       target="<= 1.4")
        results.metric("hk_latency_max_ms", stats["max_ms"], unit="ms", group="timing",
                       target="<= 1.8")
    for st in hk_windows.windows(text, level):
        results.metric(f"hk_latency_{st['name']}_max_ms", st["max_ms"], unit="ms", group="timing")
        results.metric(f"hk_latency_{st['name']}_p99_ms", st["p99_ms"], unit="ms", group="timing")
    tlm = telemetry_series(halo_check, text)
    if tlm:
        results.series("sci_out_lat", "SCI_OUT latency over time", tlm, x_label="virtual time (s)",
                       y_label="latency (ms)")
        tstats = latency_stats([int(round(y * 1000)) for _, y in tlm])
        results.metric("sci_out_latency_p99_ms", tstats["p99_ms"], unit="ms", group="timing",
                       target="<= 300")
        results.metric("sci_out_latency_max_ms", tstats["max_ms"], unit="ms", group="timing",
                       target="<= 300")
    sizes = science_size_series(halo_check, text)
    if sizes:
        results.series("sci_out_size", "SCI_OUT coded size (% of raw samples)", sizes,
                       x_label="block", y_label="% of raw", bands=[
                           {"kind": "limit", "name": "size bound 62 %", "y": 62.0}])
    for t_s, label in plan_events(level):
        results.event(t_s, "plan", label)
    log = halo_check.parse_log(text)
    for frame, lines in sorted(log.hk.items()):
        for rec in lines:
            if rec.get("lat", 0) > halo_check.DEADLINE_US and \
                    halo_check.DEADLINE_FIRST_FRAME <= frame <= halo_check.DEADLINE_LAST_FRAME:
                t_sync = (rec["t_us"] - rec["lat"]) / 1_000_000.0
                ev_t, ev_label = halo_check.nearest_plan_event(t_sync, level)
                results.event(rec["t_us"] / 1_000_000.0, "bc",
                              f"HK frame {frame} at {t_sync:.2f} s, nearest plan event "
                              f"{ev_label} at {ev_t:.2f} s, late by {rec['lat'] / 1000.0:.1f} ms",
                              "warn")
    drops = (log.end or {}).get("link_drops", 0)
    if drops:
        # Not a verdict: the BC has room for 16 replies and 2 science blocks at a time.
        results.event(10.0, "bc", f"the BC had no room for {drops} frame(s) from the FC", "warn")
    results.log("BC evidence log (graded, n1)", dump / "bc-evidence.log")
    results.log("FC console (n0, not graded)", fc_console)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dump", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--level", type=int, choices=(1, 2), default=2)
    parser.add_argument("--phase", type=int, choices=range(0, 10000), default=0)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--firmware-prj", type=Path, default=Path("/workspace/firmware/prj.conf"))
    parser.add_argument("--build-failed", default="")
    parser.add_argument("--infra-error", default="", help="the bench failed before the run")
    parser.add_argument("--build-log", type=Path, default=None)
    parser.add_argument("--trusted-changed", type=Path, default=None, help="labkit.sandbox verify's list")
    parser.add_argument("--run", type=Path, default=Path("run.json"),
                        help="what run_renode.py wrote about the Renode process")
    parser.add_argument("--fc-elf", type=Path, default=None, help="the participant's binary")
    args = parser.parse_args()

    results = Results(SCENARIO_ID, SCENARIO_TITLE, variant=f"level{args.level}")
    if hasattr(results, "baseline"):
        results.baseline(STARTER_BASELINE[args.level])
    results.run_info(level=args.level, prj_conf_level=read_prj_level(args.firmware_prj),
                     halo_phase_us=args.phase, halo_seed=args.seed,
                     virtual_seconds=0.0, matrix_only="")
    halo_check = _load_tool(TOOLS, "halo_check", "halo_check")
    if args.trusted_changed is not None:
        changed = [line for line in args.trusted_changed.read_text(errors="replace").splitlines() if line.strip()]
        with contextlib.redirect_stdout(sys.stderr):
            results.check("trusted-inputs",
                          "The grader's own files are unchanged after your code was built", False,
                          group="security",
                          detail=f"{len(changed)} trusted files differ: {'; '.join(changed[:5])}")
        print(f"trusted-inputs: FAIL {len(changed)} trusted files differ")
        table = [
            {"id": BUILD_CHECK[0], "weight": BUILD_CHECK[2], "group": BUILD_CHECK[1],
             "title": BUILD_CHECK[3]},
            {"id": RUN_CHECK[0], "weight": RUN_CHECK[1], "group": RUN_CHECK[2], "title": RUN_CHECK[3]},
            *({"id": cid, "weight": weight, "group": group, "title": title}
              for cid, weight, group, title in halo_check.CHECKS),
        ]
        with contextlib.redirect_stdout(sys.stderr):
            return results.stop_after("comparison of the trusted files", table, args.output)
    if args.infra_error:
        all_checks = [(BUILD_CHECK[0], BUILD_CHECK[2], BUILD_CHECK[1], BUILD_CHECK[3])]
        return write_void(results, args.infra_error, args.output,
                          [*all_checks, RUN_CHECK, *halo_check.CHECKS])
    build_ok = not args.build_failed
    log_path = args.build_log if args.build_log and args.build_log.is_file() else None
    results.build(build_ok, log_path=log_path)
    cid, group, weight, title = BUILD_CHECK
    add_check(results, cid, group, weight, title, build_ok,
              "flight-computer Zephyr ELF built" if build_ok else args.build_failed)
    if not build_ok:
        results.run_info(build_error=args.build_failed)
        if log_path is not None:
            results.log("build.log", log_path)
        with contextlib.redirect_stdout(sys.stderr):
            return results.write(args.output)

    hk_windows = _load_tool(TOOLS, "hk_windows", "hk_windows")
    evidence = args.dump / "bc-evidence.log"
    text = evidence.read_text(encoding="utf-8", errors="replace") if evidence.is_file() else ""
    run_end = _load_tool(TOOLS, "run_end", "run_end")
    run = run_end.load(args.run)
    if args.fc_elf is not None and args.fc_elf.is_file():
        results.firmware(args.fc_elf)  # the report then notices a second void run of this binary
    results.run_info(virtual_seconds=run.get("planned_seconds"),
                     renode_exit=run.get("exit_code"), renode_wall_s=run.get("wall_seconds"),
                     renode_cpu_s=run.get("cpu_seconds"), renode_peak_mib=run.get("peak_mib"))
    # The slices between the pace marks: processor seconds and the flight computer's busy share.
    results.run_info(**{f"renode_{key}": run[key] for key in ("busy", "busy_last", "slice_cpu", "open_cpu", "slice_busy")
                        if run.get(key) not in (None, {}, [])})
    ending = run_end.judge(run, evidence)
    if not ending.complete:
        for name in ("bc_evidence.log", "renode.log", "fc_console.log"):
            results.log(name, args.output / name)
        if ending.cause == "firmware":
            advice = "" if run.get("cpu_abort") else (
                " Look for a loop that waits without sleeping (k_busy_wait, polling the clock or a flag), "
                "an interrupt that is never switched off, or code that sends without end.")
            print(f"run-completes: FAIL {ending.text}. No other check is judged.{advice}")
        else:
            print(f"VOID: {ending.text}. This says nothing about your firmware; run again.")
    table = [{"id": cid, "weight": weight, "group": group, "title": title}
             for cid, weight, group, title in halo_check.CHECKS]
    with contextlib.redirect_stdout(sys.stderr):
        code = ending.stop(results, table, args.output)
    if code is not None:
        return code
    print(f"run-completes: PASS {ending.text}")
    reason = halo_check.void_reason(text)
    lines: list[tuple[str, bool, str]] = []
    if reason is None:
        try:
            lines = halo_check.run_checks(text, args.level)
        except Exception as exc:  # a crash of the validator is never the participant's failure
            traceback.print_exc()
            reason = f"the validator failed: {type(exc).__name__}: {exc}"
    if reason is not None:
        for name in ("bc_evidence.log", "renode.log", "fc_console.log"):
            results.log(name, args.output / name)
        return write_void(results, reason, args.output, halo_check.CHECKS)
    titles = {cid: (weight, group, title) for cid, weight, group, title in halo_check.CHECKS}
    for cid, passed, detail in lines:
        weight, group, title = titles[cid]
        print(f"{cid}: {'PASS' if passed else 'FAIL'} {detail}")
        add_check(results, cid, group, weight, title, passed, detail)
    add_run_extras(results, halo_check, hk_windows, text, args.dump, args.output / "fc_console.log",
                   args.level)
    for name in ("build.log", "renode.log"):
        path = args.output / name
        if path.is_file():
            results.log(name, path)
    with contextlib.redirect_stdout(sys.stderr):
        return results.write(args.output)


if __name__ == "__main__":
    raise SystemExit(main())