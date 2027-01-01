#!/usr/bin/env python3
"""Digital-twin commands behind the workspace scripts ``run-twin`` and ``hint``.

The persona never calls this file directly; ``session.py`` writes two small shell
wrappers into ``private/bin`` (on the persona's PATH, outside its workspace, so it cannot
edit them):

    run-twin                   run the current firmware on the twin (counted)
    run-twin --last            show the last report again (free)
    hint [N]                   show the next hint, or hint N (counted; a hint already taken is free)
    check                      compile and run the lab's native sample tests, like a terminal in
                               the IDE (free, capped per block; only when the lab defines it)
    typing-left                show this block's typed lines, allowance and minutes cost

Budgets live in ``private/state.json``; the persona can only see what is printed.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import traceback
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pace

# A log up to LOG_FULL_LINES is shown whole; a longer one shows its head and tail, and the
# full text is saved under the workspace's logs/ for the persona's file tools (the IDE
# terminal keeps the whole scrollback, so hiding it would be stricter than the real lab).
LOG_FULL_LINES = 300
LOG_HEAD_LINES = 60
LOG_TAIL_LINES = 200
# A human scrolls or searches the terminal for the red lines; the persona only gets the clip.
# So the [FAIL] lines (and their indented detail) of the hidden middle are lifted into the
# view: run r14 of GhostTag round 5 hid an endurance failure's detail behind 930 build lines.
LOG_LIFTED_LINES = 40
# What a run leaves below output/ is handed over like in the lab, with its subdirectories. The
# largest file of the scenarios so far is a 4.7 MB oven log (TimeCage); a file above the limit is
# left out and named in output/LEFT_OUT.txt, so nobody looks for it.
MAX_OUTPUT_BYTES = 8 * 1024 * 1024
MAX_OUTPUT_TOTAL = 32 * 1024 * 1024
INFRA_STATUSES = ("completed", "completed-uncollected")
# Two digits by convention; a refunded run can push the count past 99.
MAX_RUN_DIR = 99

NO_RUNS = "No runs left: the lab time is over. Write your journal."
BLOCK_CAP = "You already ran the twin {limit} times in this block. Finish the block with a journal entry and BLOCK DONE."
INFRA_FAILED = "The twin could not start (platform problem, not your code). This run was not counted. Try again."
VOID_FAILED = "The twin could not judge this run (platform problem, not your code). This run was not counted."
# One binary may use this many attempts that end void (a run retries once, so the second run of
# the same binary reaches it). The count is kept per binary in state.json, which only the harness
# writes, not taken from a results file the participant can edit.
VOID_LIMIT = 3
VOID_REPEATED = ("The twin could not judge this run. This run was not counted. The same program has now ended {count} "
                 "attempts without a verdict, and a platform fault rarely picks one program: look at what it does, "
                 "for example a loop that never sleeps. run-twin will not start this firmware again until you change it.")
VOID_REFUSED = ("This firmware has ended {count} attempts without a verdict, so run-twin does not start it again. No run "
                "was used. Change what the program does, or go back to the last version that was judged.")
FIRMWARE_ENDED = ("Your firmware did not let the run end (check run-completes), so it was judged as failed and this run "
                  "counts.")
# What the comparison with the earlier run needs of a results.json; plots, logs and evidence
# lines stay behind, because the file travels in the run's ConfigMap (1 MiB for everything).
PREVIOUS_KEYS = ("schema", "scenario", "generated_at", "run_id", "passed", "void", "verdict", "score", "summary",
                 "run", "metrics")
PREVIOUS_CHECK_KEYS = ("id", "title", "group", "passed", "detail", "expected", "actual")
PREVIOUS_MAX_BYTES = 200_000
NO_HINTS = "No hints left."
NO_SUCH_HINT = "There is no hint {n}; the hints are numbered 1 to {total}."
NO_CHECK = "This lab has no quick check; use run-twin."
CHECK_CAP = "You already used check {limit} times in this block."
CHECK_TIMEOUT = 300
STALE_LAST = "(This is run {n}. Your firmware has changed since that run; run-twin builds the current code.)"
OUT_OF_TIME = ("Typing the {typed} typed lines from this block has taken about {minutes:.0f} minutes, which "
               "uses up the {left:.0f} minutes left in the session. There is no time left for a run: write your "
               "journal and end the block with BLOCK DONE.")
OUT_OF_TIME_OVERRUN = ("Typing the {typed} typed lines from this block has taken about {minutes:.0f} minutes, which "
                       "uses up the {left:.0f} minutes left before the session's hard limit of {limit:.0f} minutes. "
                       "There is no time left for a run: write your journal and end the block with BLOCK DONE.")
QUEUE_NOTICE = "The twin was busy for {minutes:.0f} minutes; that wait is not counted."
TYPING_STATUS = ("Typing this block: {typed} typed lines (new or rewritten; deleting and moving code is "
                 "free) of your {allowance}-line allowance; as it stands this block costs {cost:g} minutes "
                 "of session time.")
OVER_ALLOWANCE = ("This block has {typed} typed lines (new or rewritten; deleting and moving code is free), "
                  "which is {over} lines over the allowance of {allowance} lines. Reduce this block's change "
                  "by reverting part of it yourself (you may move that work to the next block); {command} "
                  "will not start until the block is within the allowance.")
NO_TYPING_CLOCK = "No typing clock in this session."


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


def void_document(run_dir: Path, exit_code: int, metrics: dict[str, Any]) -> dict[str, Any] | None:
    """The results of a run that judged nothing ({} when it left none), or None for any other run.

    Exit code 3 and ``"void": true`` each say so by themselves: a void run whose results file
    was lost must not count as a failure, nor one whose exit code was lost as a pass.
    """
    if metrics.get("status") not in INFRA_STATUSES:
        return None
    doc = load_results(run_dir / "output" / "output")
    if exit_code == 3 or (doc or {}).get("void") is True:
        return doc or {}
    return None


def void_attempt(doc: dict[str, Any], tree: str) -> dict[str, str]:
    """What the archive keeps of one void attempt: the binary (or the source tree) and the cause."""
    firmware = doc.get("firmware")
    binary = firmware.get("sha256") if isinstance(firmware, dict) else None
    known = isinstance(binary, str) and re.fullmatch(r"[0-9a-f]{64}", binary)
    return {"firmware": binary if known else f"tree:{tree}", "tree": tree, "text": void_reason(doc)}


def void_attempts(state: dict[str, Any]) -> list[dict[str, str]]:
    return [attempt for run in state["runs"] for attempt in run.get("void_attempts") or []]


def void_refusal(state: dict[str, Any], tree: str) -> str | None:
    """The refusal when this source tree is known to build a binary that used up its attempts."""
    attempts = void_attempts(state)
    counts = Counter(attempt["firmware"] for attempt in attempts)
    worst = max((counts[attempt["firmware"]] for attempt in attempts if attempt["tree"] == tree), default=0)
    return VOID_REFUSED.format(count=worst) if worst >= VOID_LIMIT else None


def previous_results(state: dict[str, Any], private: Path) -> dict[str, Any] | None:
    """The session's last judged results, cut to what the kit compares, from the harness's archive.

    The workspace copy is the participant's to edit, so it is never read. Void runs judged
    nothing and are skipped, but their count per binary goes along as the kit's ``voids``.
    """
    void_doc = None
    for run in reversed(state["runs"]):
        doc = load_results(private / "runs" / run_dir_name(run["n"]) / "output" / "output")
        if doc is None or not isinstance(doc.get("checks"), list):
            continue
        if not run.get("infra_error"):
            break
        void_doc = void_doc or (doc if run.get("void") else None)
    else:
        doc = void_doc
    if doc is None:
        return None
    short = {key: doc[key] for key in PREVIOUS_KEYS if key in doc}
    short["checks"] = [{key: check[key] for key in PREVIOUS_CHECK_KEYS if key in check}
                       for check in doc["checks"] if isinstance(check, dict)]
    rows: dict[str, dict[str, Any]] = {}
    for attempt in void_attempts(state):
        if not attempt["firmware"].startswith("tree:"):
            row = rows.setdefault(attempt["firmware"], {"firmware": attempt["firmware"], "count": 0})
            row.update(count=row["count"] + 1, text=attempt["text"])
    if rows:
        short["voids"] = list(rows.values())
    return short


def save_previous(state: dict[str, Any], private: Path, run_dir: Path) -> Path | None:
    doc = previous_results(state, private)
    text = json.dumps(doc)
    if doc is None or len(text.encode()) > PREVIOUS_MAX_BYTES:
        return None
    path = run_dir / "previous-results.json"
    path.write_text(text + "\n", encoding="utf-8")
    return path


def void_reason(doc: dict[str, Any]) -> str:
    infra = doc.get("infrastructure_error")
    text = str(infra.get("text") or "").strip() if isinstance(infra, dict) else ""
    return text or "the validator could not judge the run"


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


def strip_markers(log: str) -> list[str]:
    return [line for line in log.splitlines() if not line.startswith("@@LAB_")]


def hidden_failures(lines: list[str]) -> list[str]:
    """`[FAIL]` lines and the indented detail lines right after them, at most LOG_LIFTED_LINES."""
    lifted: list[str] = []
    in_failure = False
    for line in lines:
        if line.lstrip().startswith("[FAIL]"):
            in_failure = True
            lifted.append(line)
        elif in_failure and line[:1] in (" ", "\t") and line.strip():
            lifted.append(line)
        else:
            in_failure = False
        if len(lifted) >= LOG_LIFTED_LINES:
            break
    return lifted[:LOG_LIFTED_LINES]


def visible_lines(lines: list[str], saved_as: str) -> str:
    """The whole log when short; otherwise head, a pointer to the saved copy, the failure lines
    of the part not shown, and tail."""
    if len(lines) <= LOG_FULL_LINES:
        return "\n".join(lines)
    hidden = len(lines) - LOG_HEAD_LINES - LOG_TAIL_LINES
    marker = f"[... {hidden} lines not shown here; the whole log is in {saved_as} ...]"
    shown = lines[:LOG_HEAD_LINES] + [marker]
    lifted = hidden_failures(lines[LOG_HEAD_LINES:len(lines) - LOG_TAIL_LINES])
    if lifted:
        shown += ["[failure lines from the part not shown:]"] + lifted + ["[... end of those failure lines ...]"]
    return "\n".join(shown + lines[-LOG_TAIL_LINES:])


def save_log(workspace: Path, name: str, lines: list[str]) -> str:
    """Write the marker-free log to workspace/logs/name; return the workspace-relative path."""
    logs = workspace / "logs"
    logs.mkdir(exist_ok=True)
    (logs / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return f"logs/{name}"


def participant_view(log: str, results: dict[str, Any] | None, saved_as: str = "",
                     has_report: bool = True) -> str:
    """Exactly what the persona sees: the log without lab markers, then the report, then pointers.
    The report.html pointer appears only when the image wrote one."""
    lines = strip_markers(log)
    parts = [visible_lines(lines, saved_as)]
    if results is not None:
        parts.append("=== Report ===")
        if results.get("summary"):
            parts.append(str(results["summary"]))
        build = results.get("build")
        if isinstance(build, dict) and build.get("ok") is False and build.get("first_error"):
            parts.append("The first error:")
            parts.extend(str(line) for line in build["first_error"])
        for check in results.get("checks") or []:
            title = check.get("title") or check.get("id") or "check"
            detail = check.get("detail") or ""
            if check.get("passed") is None:
                parts.append(f"[NOT JUDGED] {title}: {detail}".rstrip(": "))
            elif check.get("passed"):
                parts.append(f"[PASS] {title}")
            else:
                parts.append(f"[FAIL] {title}: {detail}".rstrip(": "))
            if check.get("hint"):
                parts.append(f"    hint: {check['hint']}")
    if saved_as:
        parts.append(f"Full log: {saved_as}")
    if has_report:
        parts.append("Full report: output/report.html")
    return "\n".join(parts) + "\n"


def collect_output(run_dir: Path, output: Path) -> None:
    """Replace the workspace output with this run's collected files, subdirectories included.

    Links are not followed, and a file over the size limits is named in LEFT_OUT.txt instead.
    """
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    source = run_dir / "output" / "output"
    if not source.is_dir():
        return
    left_out: list[str] = []
    total = 0
    # Files of the top directory first: the report never loses its place to a long log.
    for path in sorted(source.rglob("*"), key=lambda p: (len(p.relative_to(source).parts), p)):
        if path.is_symlink() or not path.is_file():
            continue
        name = path.relative_to(source)
        size = path.stat().st_size
        if size > MAX_OUTPUT_BYTES or total + size > MAX_OUTPUT_TOTAL:
            left_out.append(f"{name} ({size} bytes)")
            continue
        total += size
        (output / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, output / name)
    if left_out:
        (output / "LEFT_OUT.txt").write_text("Too large to copy here:\n" + "\n".join(left_out) + "\n",
                                             encoding="utf-8")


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


def firmware_digest(firmware: Path) -> str:
    """SHA-256 over the relative paths and bytes of the firmware tree (build dirs skipped)."""
    digest = hashlib.sha256()
    if firmware.is_dir():
        for path in sorted(firmware.rglob("*")):
            rel = path.relative_to(firmware)
            if path.is_file() and not any(part in pace.SKIP_PARTS for part in rel.parts):
                digest.update(rel.as_posix().encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def block_typed(state: dict[str, Any], private: Path) -> int | None:
    """Typed lines in the current block, or ``None`` when there is no typing clock/snapshot."""
    pace_n = state.get("pace_lines")
    start = private / "blocks" / f"b{state['block']:02d}" / "start"
    if not pace_n or not start.is_dir():
        return None
    return pace.changed_lines(start, Path(state["workspace"]) / "firmware")


def typing_status(typed: int, pace_n: int, block_minutes: int) -> str:
    allowance = pace.allowance(pace_n)
    cost = pace.block_cost_minutes(typed, pace_n, block_minutes)
    return TYPING_STATUS.format(typed=typed, allowance=allowance, cost=round(cost, 1))


def over_allowance_message(command: str, typed: int, allowance: int) -> str:
    return OVER_ALLOWANCE.format(command=command, typed=typed, allowance=allowance,
                                 over=typed - allowance)


def allowance_refusal(command: str, typed: int, pace_n: int) -> str | None:
    """The refusal when this block is over its allowance, or ``None`` when it fits."""
    allowance = pace.allowance(pace_n)
    if allowance is None or typed <= allowance:
        return None
    return over_allowance_message(command, typed, allowance)


def typing_command(private: Path, state: dict[str, Any]) -> int:
    """Print the current block's typed lines, allowance and minutes cost."""
    pace_n = state.get("pace_lines")
    typed = block_typed(state, private)
    if not pace_n or typed is None:
        print(NO_TYPING_CLOCK)
        return 0
    line = typing_status(typed, pace_n, state["block_minutes"])
    allowance = pace.allowance(pace_n)
    if typed > allowance:
        line += (f" You are {typed - allowance} lines over the allowance: reduce this block's "
                 "change by reverting part of it yourself (you may move that work to the next block).")
    print(line)
    return 0


def charged_minutes(state: dict[str, Any], private: Path) -> float:
    """Minutes the session has charged so far, including the typing of the current block."""
    base = float(state.get("minutes_used", 0.0))
    pace_n = state.get("pace_lines")
    typed = block_typed(state, private)
    if pace_n and typed is not None:
        base += pace.typing_minutes(typed, pace_n, state["block_minutes"])
    return round(base, 2)


def queue_notice(queue_seconds: float) -> str:
    return QUEUE_NOTICE.format(minutes=queue_seconds / 60) if queue_seconds > 120 else ""


def run_command(state: dict[str, Any], private: Path, *, final_auto: bool = False,
                minute: float | None = None) -> int:
    workspace = Path(state["workspace"])
    run_dir = private / "runs" / run_dir_name(len(state["runs"]) + 1)
    if minute is None:
        minute = charged_minutes(state, private)
    print("Building and running on the digital twin (takes 2-4 minutes)...", flush=True)

    stamp = utc_now()
    if not final_auto:
        state["runs_left"] -= 1
        state["block_runs"] += 1
    save_state(private, state)
    run_dir.mkdir(parents=True, exist_ok=True)
    try:
        return execute_run(state, private, workspace, run_dir, stamp, minute=minute, final_auto=final_auto)
    except Exception:  # noqa: BLE001 - any harness crash must refund the run and be recorded
        (run_dir / "traceback.txt").write_text(traceback.format_exc(), encoding="utf-8")
        state = load_state(private)
        if not final_auto:
            state["runs_left"] += 1
            state["block_runs"] -= 1
        record = {"n": len(state["runs"]) + 1, "block": state["block"], "started": stamp,
                  "exit_code": None, "passed": False, "infra_error": True, "harness_error": True,
                  "minute": round(float(minute), 2)}
        if final_auto:
            record["final_auto"] = True
        state["runs"].append(record)
        save_state(private, state)
        print(INFRA_FAILED)
        return 2


def lab_attempt(state: dict[str, Any], workspace: Path, run_dir: Path, run_id: str,
                previous: Path | None = None) -> tuple[int, dict[str, Any]]:
    """One `lab run`; returns its exit code and metrics.json (empty when the lab left none)."""
    (run_dir / "metrics.json").unlink(missing_ok=True)
    (run_dir / "output" / "output" / "results.json").unlink(missing_ok=True)
    command = [
        state["lab"], "run", "--image", state["image"], "--firmware", str(workspace / "firmware"),
        "--id", run_id, "--out", str(run_dir),
        "--collect", "/workspace/output", "--cpu", state["cpu"], "--mem", state["mem"],
        "--timeout", str(state["timeout"]),
    ]
    for item in state["env"]:
        command += ["--env", item]
    if previous is not None:
        command += ["--previous", str(previous)]
    # Capture rather than hand the file to the child: a child process of the lab that
    # inherits our stdout keeps the file offset, so later writes would land over it.
    try:
        finished = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output = finished.stdout
        exit_code = finished.returncode
    except OSError as exc:
        output = f"Could not start {command[0]}: {exc}\n".encode()
        exit_code = 127
    with (run_dir / "console.txt").open("ab") as console:
        console.write(output)
    try:
        loaded = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        loaded = {}
    return exit_code, loaded if isinstance(loaded, dict) else {}


def infra_reason(metrics: dict[str, Any], exit_code: int) -> str:
    """One plain sentence on why the platform did not run the firmware."""
    status = metrics.get("status")
    if status:
        detail = str(metrics.get("error") or "").strip()
        return f"the cluster reported {status}" + (f" ({detail[:160]})" if detail else "")
    if exit_code == 143:
        return "the run was stopped on the cluster before it started"
    return f"the lab command ended with code {exit_code} without a result"


def execute_run(state: dict[str, Any], private: Path, workspace: Path, run_dir: Path, stamp: str, *,
                minute: float = 0.0, final_auto: bool = False) -> int:
    save_firmware_tgz(workspace / "firmware", run_dir / "firmware.tgz")
    tree = firmware_digest(workspace / "firmware")
    (run_dir / "firmware.sha256").write_text(tree + "\n", encoding="utf-8")
    record: dict[str, Any] = {"started": stamp, "minute": round(float(minute), 2)}
    if final_auto:
        record["final_auto"] = True

    started = time.monotonic()
    run_id = f"{state['run_prefix']}-{run_dir.name}"
    previous = save_previous(state, private, run_dir)
    exit_code, metrics = lab_attempt(state, workspace, run_dir, run_id, previous)
    void_doc = void_document(run_dir, exit_code, metrics)
    voids: list[dict[str, str]] = []

    def note_void() -> int:
        """Record a void attempt; how many this binary has now used in the session."""
        voids.append(void_attempt(void_doc or {}, tree))
        return sum(a["firmware"] == voids[-1]["firmware"] for a in [*void_attempts(state), *voids])

    void_count = note_void() if void_doc is not None else 0
    if metrics.get("status") not in INFRA_STATUSES or 0 < void_count < VOID_LIMIT:
        # A platform hiccup (a stopped job, a refused ssh session) or a void run (the
        # validator's own instrument failed) is not the participant's problem: try once more
        # before reporting it, under a fresh run id.
        if void_doc is None and previous is not None:
            # The comparison is a convenience: a runner that refuses the file must not cost the run.
            previous = None
            record["previous_dropped"] = True
        if void_doc is not None:
            print(f"The twin could not judge this run ({void_reason(void_doc)}); trying once more.", flush=True)
        else:
            print(f"The twin did not start ({infra_reason(metrics, exit_code)}); trying once more.", flush=True)
        record["retried"] = True
        exit_code, metrics = lab_attempt(state, workspace, run_dir, f"{run_id}b", previous)
        void_doc = void_document(run_dir, exit_code, metrics)
        void_count = note_void() if void_doc is not None else 0
    if voids:
        record["void_attempts"] = voids
    if previous is not None:
        record["previous_results"] = previous.name
    digest = re.search(r"sha256:[0-9a-f]{64}", str(metrics.get("image_id") or ""))
    if digest:
        record["image_digest"] = digest[0]
    record["wall_seconds"] = round(time.monotonic() - started, 1)
    cmd_seconds = metrics.get("cmd_seconds")
    if isinstance(cmd_seconds, (int, float)) and not isinstance(cmd_seconds, bool):
        record["queue_seconds"] = round(max(0.0, record["wall_seconds"] - float(cmd_seconds)), 1)
    else:
        record["queue_seconds"] = record["wall_seconds"]

    if void_doc is not None:
        if not final_auto:
            state["runs_left"] += 1
            # A void run never costs one of the session's runs. Past the limit it keeps its place
            # in the block: another comment in the source makes a new tree of the same binary, and
            # that must not run for ever.
            if void_count <= VOID_LIMIT:
                state["block_runs"] -= 1
        reason = void_reason(void_doc)
        record.update({"n": len(state["runs"]) + 1, "block": state["block"], "exit_code": exit_code,
                       "passed": False, "infra_error": True, "infra_reason": reason, "void": True})
        save_log(workspace, f"run-{run_dir.name[1:]}.log",
                 [f"The twin could not judge this run: {reason}.", "This run was not counted.",
                  *([str(void_doc["summary"])] if void_doc.get("summary") else [])])
    elif metrics and metrics.get("status") in INFRA_STATUSES:
        try:
            log = (run_dir / "log.txt").read_text(encoding="utf-8", errors="replace")
        except OSError:
            log = ""
        results = load_results(run_dir / "output" / "output")
        if results is not None:
            checks = [c for c in results.get("checks") or [] if isinstance(c, dict)]
            judged = [c for c in checks if c.get("passed") is not None]
            total = len(judged)
            passed = sum(1 for c in judged if c.get("passed") is True)
        else:
            passed, failed = count_markers(log.splitlines())
            total = passed + failed
        saved_as = save_log(workspace, f"run-{run_dir.name[1:]}.log", strip_markers(log))
        has_report = (run_dir / "output" / "output" / "report.html").is_file()
        view = participant_view(log, results, saved_as, has_report)
        if results is not None and any(c.get("id") == "run-completes" and c.get("passed") is False for c in checks):
            record["firmware_ended_run"] = True
            view += FIRMWARE_ENDED + "\n"
        notice = queue_notice(record["queue_seconds"])
        if notice:
            view += notice + "\n"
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
            state["minutes_at_pass"] = round(float(minute), 2)
            state["passed_in_budget"] = float(minute) <= state["minutes_budget"]
    else:
        if not final_auto:
            state["runs_left"] += 1
            state["block_runs"] -= 1
        reason = infra_reason(metrics, exit_code)
        record.update({"n": len(state["runs"]) + 1, "block": state["block"], "exit_code": exit_code,
                       "passed": False, "infra_error": True, "infra_reason": reason})
        # leave something to read: the participant saw "no log, nothing to look at" before
        save_log(workspace, f"run-{run_dir.name[1:]}.log",
                 [f"The twin did not start: {reason}.", "Nothing was built or run, and this run was not counted."])

    state["runs"].append(record)
    save_state(private, state)
    if record.get("void"):
        print(VOID_REPEATED.format(count=void_count) if void_count >= VOID_LIMIT else VOID_FAILED)
        return 2
    if "infra_error" in record and record["infra_error"]:
        print(f"{INFRA_FAILED} Cause: {record['infra_reason']}.")
        return 2
    return 0 if exit_code == 0 else 1


def pick_run(private: Path) -> Path | None:
    runs = sorted((private / "runs").glob("r*/participant.txt"))
    return runs[-1] if runs else None


def last_run(private: Path) -> int:
    path = pick_run(private)
    if path is None:
        print("No runs yet.")
        return 0
    sys.stdout.write(path.read_text(encoding="utf-8"))
    try:
        then = (path.parent / "firmware.sha256").read_text(encoding="utf-8").strip()
        workspace = Path(load_state(private)["workspace"])
    except (OSError, json.JSONDecodeError, KeyError):
        return 0
    if then != firmware_digest(workspace / "firmware"):
        print(STALE_LAST.format(n=int(path.parent.name[1:])))
    return 0


def take_hint(private: Path, state: dict[str, Any], wanted: int | None = None) -> int:
    """The lowest hint not taken yet, or hint ``wanted``; repeating a taken hint is free."""
    try:
        hints = json.loads((private / "hints.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        hints = []
    taken = {hint["n"] for hint in state["hints"]}
    if wanted is not None:
        if not 1 <= wanted <= len(hints):
            print(NO_SUCH_HINT.format(n=wanted, total=len(hints)))
            return 3
        if wanted in taken:
            print(f"Hint {wanted} (taken before): {hints[wanted - 1]}")
            return 0
        n = wanted
    else:
        free = [k for k in range(1, len(hints) + 1) if k not in taken]
        n = free[0] if free else 0
    if state["hints_left"] == 0 or n == 0:
        print(NO_HINTS)
        return 3
    text = hints[n - 1]
    state["hints"].append({"n": n, "block": state["block"], "at": utc_now()})
    state["hints_left"] -= 1
    save_state(private, state)
    seen = Path(state["workspace"]) / "hints-seen.md"
    with seen.open("a", encoding="utf-8") as handle:
        handle.write(f"\n## Hint {n}\n{text}\n")
    print(f"Hint {n}: {text}")
    return 0



def check_command(private: Path, state: dict[str, Any]) -> int:
    """Compile and run the lab's native sample tests on the cluster, outside the twin."""
    if not state.get("check_cmd"):
        print(NO_CHECK)
        return 3
    limit = state.get("max_block_checks", 6)
    if state.get("block_checks", 0) >= limit:
        print(CHECK_CAP.format(limit=limit))
        return 3
    pace_n = state.get("pace_lines")
    typed = block_typed(state, private)
    if pace_n and typed is not None:
        refusal = allowance_refusal("check", typed, pace_n)
        if refusal:
            print(refusal)
            return 4
        print(typing_status(typed, pace_n, state["block_minutes"]))
    checks = state.setdefault("checks", [])
    n = len(checks) + 1
    check_dir = private / "checks" / f"c{n:02d}"
    check_dir.mkdir(parents=True, exist_ok=True)
    workspace = Path(state["workspace"])

    def attempt(run_id: str) -> tuple[int, dict[str, Any], str]:
        command = [
            state["lab"], "run", "--image", state["image"], "--firmware", str(workspace / "firmware"),
            "--id", run_id, "--out", str(check_dir),
            "--cpu", "1", "--mem", "1Gi", "--timeout", str(CHECK_TIMEOUT), "--cmd", state["check_cmd"],
        ]
        for stale in ("metrics.json", "log.txt"):
            (check_dir / stale).unlink(missing_ok=True)
        try:
            finished = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            (check_dir / "console.txt").write_bytes(finished.stdout)
            code = finished.returncode
        except OSError as exc:
            (check_dir / "console.txt").write_text(f"Could not start {command[0]}: {exc}\n", encoding="utf-8")
            code = 127
        try:
            found = json.loads((check_dir / "metrics.json").read_text(encoding="utf-8"))
            text = (check_dir / "log.txt").read_text(encoding="utf-8", errors="replace")
        except (OSError, json.JSONDecodeError):
            found, text = {}, ""
        return code, found if isinstance(found, dict) else {}, text

    print("Compiling your firmware with the native sample tests (no twin run)...", flush=True)
    started, stamp = time.monotonic(), utc_now()
    run_id = f"{state['run_prefix']}-{check_dir.name}"
    exit_code, metrics, log = attempt(run_id)
    retried = False
    if metrics.get("status") not in INFRA_STATUSES:
        # Round 6: a pod evicted for DiskPressure came back with no exit code and an empty log,
        # and the participant read it as a compile error. Try once more under a fresh id.
        print(f"The check did not start ({infra_reason(metrics, exit_code)}); trying once more.", flush=True)
        retried = True
        exit_code, metrics, log = attempt(f"{run_id}b")
    infra = metrics.get("status") not in INFRA_STATUSES
    state = load_state(private)
    record: dict[str, Any] = {
        "n": n, "block": state["block"], "started": stamp, "exit_code": exit_code,
        "wall_seconds": round(time.monotonic() - started, 1), "infra_error": infra,
    }
    if retried:
        record["retried"] = True
    if infra:
        record["infra_reason"] = infra_reason(metrics, exit_code)
    state.setdefault("checks", []).append(record)
    if not infra:
        state["block_checks"] = state.get("block_checks", 0) + 1
    save_state(private, state)
    if infra:
        print(f"The check could not start ({record['infra_reason']}): a platform problem, not your code. "
              "It was not counted.")
        return 2
    lines = strip_markers(log)
    saved_as = save_log(workspace, f"check-{n:02d}.log", lines)
    sys.stdout.write(visible_lines(lines, saved_as) + "\n")
    print(f"Full log: {saved_as}")
    print(f"check finished with exit code {exit_code}.")
    return 0 if exit_code == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="build and run the current firmware on the twin")
    run.add_argument("--session", required=True, type=Path, help="private session directory")
    run.add_argument("--last", action="store_true", help="show the last result again, free of charge")
    hint = sub.add_parser("hint", help="show the next hint, or hint N")
    hint.add_argument("--session", required=True, type=Path, help="private session directory")
    hint.add_argument("number", nargs="?", type=int, help="the hint to take")
    check = sub.add_parser("check", help="compile and run the native sample tests")
    check.add_argument("--session", required=True, type=Path, help="private session directory")
    final = sub.add_parser("final-run", help="run the current firmware once at the end, outside the run budget")
    final.add_argument("--session", required=True, type=Path, help="private session directory")
    typing = sub.add_parser("typing-left", help="show this block's typed lines, allowance and minutes cost")
    typing.add_argument("--session", required=True, type=Path, help="private session directory")
    # Task statements advertise `check path/to/firmware`; the session has one firmware tree,
    # so the path is accepted and ignored instead of ending in a usage error.
    check.add_argument("path", nargs="?", help="ignored: the session's firmware is checked")
    args = parser.parse_args()

    if args.command == "run" and args.last:
        return last_run(args.session)

    try:
        state = load_state(args.session)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Cannot read the session state in {args.session}: {exc}")
        return 1

    if args.command == "final-run":
        return run_command(state, args.session, final_auto=True, minute=float(state.get("minutes_used", 0.0)))
    if args.command == "hint":
        return take_hint(args.session, state, args.number)
    if args.command == "check":
        return check_command(args.session, state)
    if args.command == "typing-left":
        return typing_command(args.session, state)

    if state["runs_left"] == 0:
        print(NO_RUNS)
        return 3
    if state["block_runs"] >= state["max_block_runs"]:
        print(BLOCK_CAP.format(limit=state["max_block_runs"]))
        return 3
    refusal = void_refusal(state, firmware_digest(Path(state["workspace"]) / "firmware")) if void_attempts(state) else None
    if refusal:
        print(refusal)
        return 4
    pace_n = state.get("pace_lines")
    typed = block_typed(state, args.session)
    if pace_n and typed is not None:
        refusal = allowance_refusal("run-twin", typed, pace_n)
        if refusal:
            print(refusal)
            return 4
        print(typing_status(typed, pace_n, state["block_minutes"]))
        # Pro rata: a block with little typing may still run when less than a block is left.
        minutes = pace.typing_minutes(typed, pace_n, state["block_minutes"])
        factor = state.get("overrun_factor", 1.0)
        limit = state["minutes_budget"] * factor
        left = limit - state["minutes_used"]
        if minutes > left:
            state["time_refusals"] = state.get("time_refusals", 0) + 1
            save_state(args.session, state)
            if factor > 1.0:
                print(OUT_OF_TIME_OVERRUN.format(typed=typed, minutes=minutes, left=left, limit=limit))
            else:
                print(OUT_OF_TIME.format(typed=typed, minutes=minutes, left=left))
            return 4
    return run_command(state, args.session)


if __name__ == "__main__":
    raise SystemExit(main())
