#!/usr/bin/env python3
"""Digital-twin commands behind the workspace scripts ``run-twin`` and ``hint``.

The persona never calls this file directly; ``session.py`` writes two small shell
wrappers into ``private/bin`` (on the persona's PATH, outside its workspace, so it cannot
edit them):

    run-twin                   run the current firmware on the twin (counted)
    run-twin --last            show the last report again (free)
    hint                       show the next hint (counted)

Budgets live in ``private/state.json``; the persona can only see what is printed.
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pace

LOG_TAIL_LINES = 150
MAX_OUTPUT_BYTES = 2 * 1024 * 1024
INFRA_STATUSES = ("completed", "completed-uncollected")
# Two digits by convention; a refunded run can push the count past 99.
MAX_RUN_DIR = 99

NO_RUNS = "No runs left: the lab time is over. Write your journal."
BLOCK_CAP = "You already ran the twin {limit} times in this block. Finish the block with a journal entry and BLOCK DONE."
INFRA_FAILED = "The twin could not start (platform problem, not your code). This run was not counted. Try again."
NO_HINTS = "No hints left."
OUT_OF_TIME = ("Typing the {typed} lines you changed this block has taken about {minutes:.0f} minutes, which "
               "uses up the {left:.0f} minutes left in the session. There is no time left for a run: write your "
               "journal and end the block with BLOCK DONE.")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_state(private: Path) -> dict[str, Any]:
    return json.loads((private / "state.json").read_text(encoding="utf-8"))


def save_state(private: Path, state: dict[str, Any]) -> None:
    """Write state.json atomically: a run must never leave a half-written state behind."""
    target = private / "state.json"
    fd, tmp = tempfile.mkstemp(dir=private, prefix=".state-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(state, indent=2) + "\n")
    os.replace(tmp, target)


def run_dir_name(n: int) -> str:
    return f"r{min(n, MAX_RUN_DIR):02d}"


def load_results(output: Path) -> dict[str, Any] | None:
    try:
        doc = json.loads((output / "results.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return doc if isinstance(doc, dict) else None


def count_markers(lines: list[str]) -> tuple[int, int]:
    passed = 0
    failed = 0
    for line in lines:
        stripped = line.lstrip()
        if stripped.startswith("[PASS]"):
            passed += 1
        elif stripped.startswith("[FAIL]"):
            failed += 1
    return passed, failed


def participant_view(log: str, results: dict[str, Any] | None) -> str:
    """Exactly what the persona sees: the log without lab markers, then the report, then a pointer."""
    lines = [line for line in log.splitlines() if not line.startswith("@@LAB_")]
    parts = ["\n".join(lines[-LOG_TAIL_LINES:])]
    if results is not None:
        parts.append("=== Report ===")
        if results.get("summary"):
            parts.append(str(results["summary"]))
        for check in results.get("checks") or []:
            title = check.get("title") or check.get("id") or "check"
            detail = check.get("detail") or ""
            if check.get("passed"):
                parts.append(f"[PASS] {title}")
            else:
                parts.append(f"[FAIL] {title}: {detail}".rstrip(": "))
            if check.get("hint"):
                parts.append(f"    hint: {check['hint']}")
    parts.append("Full report: output/report.html")
    return "\n".join(parts) + "\n"


def collect_output(run_dir: Path, output: Path) -> None:
    """Replace the workspace output with this run's collected files (no subdirectories, size limit)."""
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    source = run_dir / "output" / "output"
    if not source.is_dir():
        return
    for path in sorted(source.iterdir()):
        if not path.is_file() or path.stat().st_size > MAX_OUTPUT_BYTES:
            continue
        shutil.copyfile(path, output / path.name)


def save_firmware_tgz(firmware: Path, target: Path) -> None:
    # The temporary file lives next to the target: os.replace cannot cross filesystems.
    with tempfile.NamedTemporaryFile(suffix=".tgz", delete=False, dir=target.parent) as tmp:
        tmp_name = tmp.name
    try:
        with tarfile.open(tmp_name, "w:gz") as archive:
            for path in sorted(firmware.rglob("*")):
                rel = path.relative_to(firmware).as_posix()
                if not path.is_file() or any(part in ("build", ".git") for part in rel.split("/")):
                    continue
                archive.add(path, arcname=rel)
        os.replace(tmp_name, target)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def run_command(state: dict[str, Any], private: Path) -> int:
    workspace = Path(state["workspace"])
    run_dir = private / "runs" / run_dir_name(len(state["runs"]) + 1)
    print("Building and running on the digital twin (takes 2-4 minutes)...", flush=True)

    stamp = utc_now()
    state["runs_left"] -= 1
    state["block_runs"] += 1
    save_state(private, state)
    run_dir.mkdir(parents=True, exist_ok=True)
    try:
        return execute_run(state, private, workspace, run_dir, stamp)
    except Exception:  # noqa: BLE001 - any harness crash must refund the run and be recorded
        (run_dir / "traceback.txt").write_text(traceback.format_exc(), encoding="utf-8")
        state = load_state(private)
        state["runs_left"] += 1
        state["block_runs"] -= 1
        state["runs"].append({"n": len(state["runs"]) + 1, "block": state["block"], "started": stamp,
                              "exit_code": None, "passed": False, "infra_error": True, "harness_error": True})
        save_state(private, state)
        print(INFRA_FAILED)
        return 2


def execute_run(state: dict[str, Any], private: Path, workspace: Path, run_dir: Path, stamp: str) -> int:
    save_firmware_tgz(workspace / "firmware", run_dir / "firmware.tgz")
    record: dict[str, Any] = {"started": stamp}

    command = [
        state["lab"], "run", "--image", state["image"], "--firmware", str(workspace / "firmware"),
        "--id", f"{state['run_prefix']}-{run_dir.name}", "--out", str(run_dir),
        "--collect", "/workspace/output", "--cpu", state["cpu"], "--mem", state["mem"],
        "--timeout", str(state["timeout"]),
    ]
    for item in state["env"]:
        command += ["--env", item]

    started = time.monotonic()
    # Capture rather than hand the file to the child: a child process of the lab that
    # inherits our stdout keeps the file offset, so later writes would land over it.
    try:
        finished = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output = finished.stdout
        exit_code = finished.returncode
    except OSError as exc:
        output = f"Could not start {command[0]}: {exc}\n".encode()
        exit_code = 127
    (run_dir / "console.txt").write_bytes(output)
    record["wall_seconds"] = round(time.monotonic() - started, 1)

    metrics: dict[str, Any] = {}
    try:
        loaded = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            metrics = loaded
    except (OSError, json.JSONDecodeError):
        metrics = {}

    if metrics and metrics.get("status") in INFRA_STATUSES:
        try:
            log = (run_dir / "log.txt").read_text(encoding="utf-8", errors="replace")
        except OSError:
            log = ""
        results = load_results(run_dir / "output" / "output")
        if results is not None:
            checks = [c for c in results.get("checks") or [] if isinstance(c, dict)]
            total = len(checks)
            passed = sum(1 for c in checks if c.get("passed"))
        else:
            passed, failed = count_markers(log.splitlines())
            total = passed + failed
        view = participant_view(log, results)
        (run_dir / "participant.txt").write_text(view, encoding="utf-8")
        collect_output(run_dir, workspace / "output")
        print(view)
        record.update({
            "n": len(state["runs"]) + 1, "block": state["block"], "exit_code": exit_code,
            "passed": exit_code == 0, "checks_passed": passed, "checks_total": total,
            "node": metrics.get("node"), "cmd_seconds": metrics.get("cmd_seconds"),
            "memory_peak_bytes": metrics.get("memory_peak_bytes"), "infra_error": False,
        })
        if exit_code == 0:
            state["passed"] = True
    else:
        state["runs_left"] += 1
        state["block_runs"] -= 1
        record.update({"n": len(state["runs"]) + 1, "block": state["block"], "exit_code": exit_code,
                       "passed": False, "infra_error": True})

    state["runs"].append(record)
    save_state(private, state)
    if "infra_error" in record and record["infra_error"]:
        print(INFRA_FAILED)
        return 2
    return 0 if exit_code == 0 else 1


def pick_run(private: Path) -> Path | None:
    runs = sorted((private / "runs").glob("r*/participant.txt"))
    return runs[-1] if runs else None


def last_run(private: Path) -> int:
    path = pick_run(private)
    if path is None:
        print("No runs yet.")
    else:
        sys.stdout.write(path.read_text(encoding="utf-8"))
    return 0


def take_hint(private: Path, state: dict[str, Any]) -> int:
    try:
        hints = json.loads((private / "hints.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        hints = []
    if state["hints_left"] == 0 or len(state["hints"]) >= len(hints):
        print(NO_HINTS)
        return 3
    n = len(state["hints"]) + 1
    text = hints[n - 1]
    state["hints"].append({"n": n, "block": state["block"], "at": utc_now()})
    state["hints_left"] -= 1
    save_state(private, state)
    seen = Path(state["workspace"]) / "hints-seen.md"
    with seen.open("a", encoding="utf-8") as handle:
        handle.write(f"\n## Hint {n}\n{text}\n")
    print(f"Hint {n}: {text}")
    return 0

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="build and run the current firmware on the twin")
    run.add_argument("--session", required=True, type=Path, help="private session directory")
    run.add_argument("--last", action="store_true", help="show the last result again, free of charge")
    hint = sub.add_parser("hint", help="show the next hint")
    hint.add_argument("--session", required=True, type=Path, help="private session directory")
    args = parser.parse_args()

    if args.command == "run" and args.last:
        return last_run(args.session)

    try:
        state = load_state(args.session)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Cannot read the session state in {args.session}: {exc}")
        return 1

    if args.command == "hint":
        return take_hint(args.session, state)

    if state["runs_left"] == 0:
        print(NO_RUNS)
        return 3
    if state["block_runs"] >= state["max_block_runs"]:
        print(BLOCK_CAP.format(limit=state["max_block_runs"]))
        return 3
    pace_n = state.get("pace_lines")
    start = args.session / "blocks" / f"b{state['block']:02d}" / "start"
    if pace_n and start.is_dir():
        typed = pace.changed_lines(start, Path(state["workspace"]) / "firmware")
        minutes = pace.block_cost_minutes(typed, pace_n, state["block_minutes"])
        left = state["minutes_budget"] - state["minutes_used"]
        if minutes > left:
            state["time_refusals"] = state.get("time_refusals", 0) + 1
            save_state(args.session, state)
            print(OUT_OF_TIME.format(typed=typed, minutes=minutes, left=left))
            return 4
    return run_command(state, args.session)


if __name__ == "__main__":
    raise SystemExit(main())