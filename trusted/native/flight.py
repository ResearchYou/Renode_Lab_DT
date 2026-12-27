#!/usr/bin/env python3
"""Fly an evaluation (run A and run B) of the host model's reference or a driver variant.

    flight.py --variant reference --seed 1 --level 1 --out DIR
    flight.py --variant drain_delayed_6ms --seed 2 --level 2 --out DIR
    flight.py --judge-dir DIR [--level L]

An evaluation has two runs of the same seed's part (SPEC section 4): run A ("the gauge",
good PROM, 10 s L1 / 30 s L2, every check) and run B ("the rejected part", one PROM CRC bit
flipped, 2 s at both levels, no 0xFF window, no brown-out, prom-crc and run-completes only).
Writes DIR/a and DIR/b, each with tm24.log, uart.log (trusted `<t_us> <text>` lines) and
plan.txt, runs the SPEC section 5 checks, prints one line per check and exits 0 (all passed),
1 (a check failed) or 3 (void: a void run A or a void run B voids the evaluation).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import checks  # noqa: E402
import logparse  # noqa: E402
import plan as tm_plan  # noqa: E402
import tm24  # noqa: E402

LOG_UART_RE = re.compile(r"^\d+ UART ")
TRUNCATION_SLACK_US = 100000


def _write_results(path: Path, findings: list[checks.Finding], level: int, seed: int,
                   variant: str) -> None:
    any_fail = any(f.status == "fail" for f in findings)
    any_void = any(f.status == "void" for f in findings)
    # A failed check always makes the verdict fail; void only when nothing failed and
    # something on the trusted side was not judged (task tm06 item 5).
    is_void = any_void and not any_fail
    passed = not any_void and not any_fail
    verdict = "fail" if any_fail else ("void" if any_void else "pass")
    doc = {
        "scenario": {"id": "tidemark", "title": "TideMark", "variant": f"level-{level}"},
        "passed": passed,
        "void": is_void,
        "verdict": verdict,
        "run": {"seed": seed, "level": level, "variant": variant,
                "runs": ["a", "b"]},
        "build": {"ok": True},
        "checks": [
            {"id": f.id, "title": f.id, "group": "functional", "required": True,
             "passed": None if f.status == "void" else (f.status == "pass"), "detail": f.detail}
            for f in findings
        ],
    }
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def _check_ids(level: int) -> tuple[str, ...]:
    return (checks.RUN_CHECKS_L1 if level == 1 else checks.RUN_CHECKS_L2) + ("run-completes",)


def _void_findings(level: int, why: str) -> list[checks.Finding]:
    return [checks.Finding(c, "void", f"not judged: {why}") for c in _check_ids(level)]


def _load_run(directory: Path, label: str, assume_complete: bool):
    """Load one run directory; returns (checks.Run|None, void_reason)."""
    log_path = directory / "tm24.log"
    uart_path = directory / "uart.log"
    plan_path = directory / "plan.txt"
    if not log_path.is_file():
        return None, f"{label} missing {log_path.name}"
    if not uart_path.is_file():
        return None, f"{label} missing {uart_path.name}"
    if not plan_path.is_file():
        return None, f"{label} missing {plan_path.name}"
    try:
        parsed = logparse.parse(log_path.read_text(encoding="utf-8"))
    except logparse.LogParseError as exc:
        return None, f"{label} tm24.log truncated/cut: {exc}"
    except Exception as exc:  # noqa: BLE001
        return None, f"{label} unreadable tm24.log: {exc}"
    uart = checks.parse_uart(uart_path.read_text(encoding="utf-8", errors="replace"))
    try:
        plan_d = tm_plan.load(plan_path)
    except Exception as exc:  # noqa: BLE001
        return None, f"{label} unreadable plan.txt: {exc}"
    has_end = any(len(line.split()) >= 2 and line.split()[1] == "END"
                  for line in parsed.lines)
    if not parsed.frames and not parsed.events and not has_end:
        if not assume_complete:
            return None, f"{label} tm24.log has no lines (no end marker)"
    log_last = checks._last_time(parsed)
    timed_uart = [u.t_us for u in uart if u.t_us is not None]
    if timed_uart and not has_end:
        return None, (f"{label} tm24.log has no END marker (log truncated or last line "
                      f"missing)")
    if timed_uart:
        uart_last = max(timed_uart)
        if log_last + TRUNCATION_SLACK_US < uart_last:
            return None, (f"{label} tm24.log ends at {log_last} us, uart.log at "
                          f"{uart_last} us (log truncated)")
    return checks.Run(parsed, uart, plan_d, complete=True), ""


def _findings_for_pair(dir_a: Path, dir_b: Path, level: int,
                       assume_complete: bool) -> tuple[list[checks.Finding], str]:
    run_a, why_a = _load_run(dir_a, "run A", assume_complete)
    run_b, why_b = _load_run(dir_b, "run B", assume_complete)
    if run_a is None or run_b is None:
        why = why_a or why_b
        return _void_findings(level, why), "void"
    findings = checks.run_checks(run_a, run_b, level)
    findings.append(checks.Finding(
        "run-completes", "pass",
        "run A and run B reached their end markers (run B ends within its 2 s)"))
    return findings, ""


def _fly(name: str, d: dict, seed: int, level: int, end_us: int, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    tm_plan.write(d, out / "plan.txt", level)
    chip = tm24.Chip(d, level, log_enabled=True)
    if name in ("reference", "ref"):
        drv = tm24.RefDriver(chip, level, end_us)
    else:
        import variants  # noqa: PLC0415 - the mutants; not in the scenario image
        drv = variants.make(name, chip, level, end_us)
    uart = drv.run()
    hung = bool(getattr(drv, "hung", False))
    model_log = [line for line in chip.log_lines if not LOG_UART_RE.match(line)]
    if not hung:
        model_log.append(f"{end_us} END")
    (out / "tm24.log").write_text("\n".join(model_log) + ("\n" if model_log else ""),
                                  encoding="utf-8")
    uart_lines = "".join(f"{int(round(t))} {text}\n" for t, text in uart)
    (out / "uart.log").write_text(uart_lines, encoding="utf-8")
    return hung, chip


def run_variant(name: str, seed: int, level: int, out: Path,
                quiet: bool = False) -> tuple[list[checks.Finding], int]:
    out = Path(out)
    a_dir, b_dir = out / "a", out / "b"
    d_a = tm_plan.draw_a(seed, level)
    d_b = tm_plan.draw_b(seed, level)
    end_a = tm24.L1_END_US if level == 1 else tm24.L2_END_US
    h_a, chip_a = _fly(name, d_a, seed, level, end_a, a_dir)
    h_b, chip_b = _fly(name, d_b, seed, level, tm24.RUN_B_END_US, b_dir)
    if h_a or h_b:
        where = "run A" if h_a else "run B"
        end_us = end_a if h_a else tm24.RUN_B_END_US
        now = chip_a.now if h_a else chip_b.now
        findings = [checks.Finding(
            "run-completes", "fail",
            f"the run did not reach its end ({where}): firmware hang, model log stops at "
            f"{now} us of {end_us} us (no end marker)")]
        code = 1
        _write_results(out / "results.json", findings, level, seed, name)
        if not quiet:
            for f in findings:
                print(f"{f.id}: {f.status.upper()} {f.detail}")
        return findings, code
    findings, _ = _findings_for_pair(a_dir, b_dir, level, assume_complete=True)
    if any(f.status == "fail" for f in findings):
        code = 1
    elif any(f.status == "void" for f in findings):
        code = 3
    else:
        code = 0
    _write_results(out / "results.json", findings, level, seed, name)
    if not quiet:
        for f in findings:
            print(f"{f.id}: {f.status.upper()} {f.detail}")
    return findings, code


def judge_dir(directory: Path, level: int | None = None, out: Path | None = None,
              quiet: bool = False) -> tuple[list[checks.Finding], int]:
    directory = Path(directory)
    if level is None:
        try:
            level = int(tm_plan.load(directory / "a" / "plan.txt").get("level", 2))
        except Exception as exc:  # noqa: BLE001
            findings = [checks.Finding(c, "void", f"not judged: unreadable plan.txt: {exc}")
                        for c in checks.RUN_CHECKS_L1]
            return findings, 3
    findings, _ = _findings_for_pair(directory / "a", directory / "b", level,
                                     assume_complete=False)
    if any(f.status == "fail" for f in findings):
        code = 1
    elif any(f.status == "void" for f in findings):
        code = 3
    else:
        code = 0
    if out is not None:
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        _write_results(out / "results.json", findings, level, 0, f"judge:{directory.name}")
    if not quiet:
        for f in findings:
            print(f"{f.id}: {f.status.upper()} {f.detail}")
    return findings, code


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Fly one TideMark evaluation (run A and run B).")
    ap.add_argument("--variant", default="reference")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--level", type=int, choices=(1, 2))
    ap.add_argument("--out", type=Path)
    ap.add_argument("--judge-dir", type=Path)
    args = ap.parse_args(argv)
    if args.judge_dir is not None:
        level = args.level
        findings, code = judge_dir(args.judge_dir, level, args.out, quiet=False)
        return code
    if args.level is None or args.out is None:
        ap.error("--level and --out are required unless --judge-dir is given")
    findings, code = run_variant(args.variant, args.seed, args.level, args.out, quiet=False)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
