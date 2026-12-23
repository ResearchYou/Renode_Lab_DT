#!/usr/bin/env python3
"""Turn the 31 token check lines into /workspace/output/results.json and report.html.

    lab_results.py --output /workspace/output --run-log /tmp/yubikey-run.log \
        [--build-log /workspace/output/build.log] [--build-failed]

The graded run prints 31 `[PASS] <name>` / `[FAIL] <name>: <detail>` lines. Each
becomes one labkit check whose id is the lower-case check name with non-alphanumeric
characters replaced by `_` (for example `LOW_NONCE_NOT_FULL` -> `low_nonce_not_full`).
A build failure writes results.json with build.ok=false and a report.html that shows
the compiler error lines. Exits 0 only when the build succeeded and every check passed.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, "/opt/labkit")
from labkit import Results  # noqa: E402

SCENARIO_ID = "yubikey"
SCENARIO_TITLE = "YubiKey level 3: challenge-response token that survives a power cut"
VARIANT = "level3"

REQUEST_LABELS = [
    "GET_INFO",
    "AUTH_FIRST",
    "REPLAY_NEXT_SEQ",
    "AUTH_101",
    "AUTH_102",
    "AUTH_103",
    "LOW_NONCE_NOT_FULL",
    "REPLAY_DISTANCE_2",
    "REPLAY_SAME_SEQ",
    "REPLAY_NO_TOUCH",
    "BAD_CRC_REPLAY",
    "UNKNOWN_CMD",
    "NONCE_NEW_CHALLENGE",
    "NONCE_LAST_BYTE",
    "AUTH_104",
    "AUTH_105",
    "AUTH_106",
    "AUTH_107",
    "AUTH_108",
    "AUTH_109",
    "REPLAY_STALE",
    "STALE_BOUNDARY",
    "REPLAY_IN_WINDOW",
    "AUTH_FRESH",
    "BAD_CRC_UNKNOWN_CMD",
    "RING_HOLDS_EIGHT",
]

FUNCTIONAL_LABELS = {
    "GET_INFO", "AUTH_FIRST", "AUTH_101", "AUTH_102", "AUTH_103",
    "LOW_NONCE_NOT_FULL", "NONCE_NEW_CHALLENGE", "NONCE_LAST_BYTE",
    "AUTH_104", "AUTH_105", "AUTH_106", "AUTH_107", "AUTH_108", "AUTH_109",
    "STALE_BOUNDARY", "AUTH_FRESH",
}
REPLAY_LABELS = {
    "REPLAY_NEXT_SEQ", "REPLAY_DISTANCE_2", "REPLAY_SAME_SEQ",
    "REPLAY_NO_TOUCH", "REPLAY_STALE", "REPLAY_IN_WINDOW",
    "RING_HOLDS_EIGHT",
}
PRECEDENCE_LABELS = {"BAD_CRC_REPLAY", "UNKNOWN_CMD", "BAD_CRC_UNKNOWN_CMD"}

REPORT_LABEL = "report.html written to /workspace/output"
CHECK_NAMES = ["Token boot", "POWER_CUT"] + REQUEST_LABELS + [
    "Script completion", REPORT_LABEL, "FLASH_WEAR",
]

LINE_RE = re.compile(r"^\[(PASS|FAIL)\]\s+(.+?)\s*$")


def check_id(name: str) -> str:
    ident = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return ident[:64]


def check_group(name: str) -> str:
    if name in REPLAY_LABELS:
        return "security"
    if name in PRECEDENCE_LABELS or name == "POWER_CUT":
        return "robustness"
    if name == "FLASH_WEAR":
        return "efficiency"
    if name in FUNCTIONAL_LABELS or name in (
        "Token boot", "Script completion", REPORT_LABEL,
    ):
        return "functional"
    return "functional"


POWER_CUT_CHECKS = ("LOW_NONCE_NOT_FULL", "REPLAY_DISTANCE_2", "REPLAY_SAME_SEQ")
POWER_CUT_SPECIFIC = {
    "LOW_NONCE_NOT_FULL":
        "request 7 is accepted only when the restored ring count (4 of 8 pairs) is known",
    "REPLAY_DISTANCE_2":
        "request 8 is a replay of a pair accepted before the power cut",
    "REPLAY_SAME_SEQ":
        "request 9 is a replay of a pair accepted before the power cut under the same HID sequence number",
}
FLASH_WEAR_HINT = (
    "Erasing sector 1 on every AUTH would wear real flash out: append the record "
    "to a blank slot and erase only when the sector is full (docs/hints.md, "
    "Hint 3: how to save a record)."
)


def check_hint(name: str, restored_after_reset: bool | None = None) -> str:
    if name == "FLASH_WEAR":
        return FLASH_WEAR_HINT
    if name in POWER_CUT_CHECKS:
        specific = POWER_CUT_SPECIFIC[name]
        if restored_after_reset is None:
            return (f"{specific}; implement persist_state() on every accepted AUTH and "
                    "restore_state() at boot (docs/hints.md).")
        if not restored_after_reset:
            return (f"{specific}, but the log shows no \"restored\" line after the "
                    "reset: restore_state() is not loading the saved record at boot "
                    "(docs/hints.md, hints 5-6).")
        return (f"{specific}; the log shows a \"restored\" line after the reset, so "
                "persist_state() must save the counter and ring after every accepted "
                "AUTH (docs/hints.md, Hint 3).")
    return ""


def log_restored_after_reset(run_log: Path | None) -> bool | None:
    if run_log is None or not run_log.is_file():
        return None
    text = run_log.read_text(encoding="utf-8", errors="replace")
    boot = text.rfind("TOKEN: boot")
    if boot < 0:
        return False
    return "restored" in text[boot:].lower()


def parse_run_log(path: Path) -> dict[str, tuple[bool, str]]:
    found: dict[str, tuple[bool, str]] = {}
    if not path.is_file():
        return found
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        match = LINE_RE.match(raw)
        if not match:
            continue
        passed = match.group(1) == "PASS"
        rest = match.group(2)
        name, sep, detail = rest.partition(": ")
        if not sep:
            name, detail = rest, ""
        found.setdefault(name.strip(), (passed, detail.strip()))
    return found


def record_empty_checks(results: Results, detail: str) -> None:
    for name in CHECK_NAMES:
        results.check(
            check_id(name), name, False,
            group=check_group(name), weight=1, required=True,
            detail=detail, hint=check_hint(name, None),
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=Path("/workspace/output"))
    parser.add_argument("--run-log", type=Path, default=None)
    parser.add_argument("--build-log", type=Path, default=None)
    parser.add_argument("--build-failed", action="store_true")
    args = parser.parse_args()

    build_log = args.build_log if args.build_log and args.build_log.is_file() else None
    results = Results(SCENARIO_ID, SCENARIO_TITLE, variant=VARIANT)

    # labkit prints a line per check; keep stdout clean for the legacy check lines.
    with contextlib.redirect_stdout(io.StringIO()):
        if args.build_failed:
            results.build(False, log_path=build_log)
            results.run_info(build_failed=True)
            record_empty_checks(results, "not run: firmware build failed")
            if build_log is not None:
                results.log("build.log", build_log)
        else:
            results.build(True, log_path=build_log)
            found = parse_run_log(args.run_log) if args.run_log else {}
            restored = log_restored_after_reset(args.run_log)
            for name in CHECK_NAMES:
                if name in found:
                    passed, detail = found[name]
                else:
                    passed, detail = False, "expected check line not found in run output"
                results.check(
                    check_id(name), name, passed,
                    group=check_group(name), weight=1, required=True,
                    detail=detail, hint=check_hint(name, restored),
                )
            for log_name, path in (
                ("token UART", args.output / "token_uart.txt"),
                ("Renode log", args.output / "renode.log"),
            ):
                if path.is_file():
                    results.log(log_name, path)
            if build_log is not None:
                results.log("build.log", build_log)
            if args.run_log is not None and args.run_log.is_file():
                results.log("run output", args.run_log)

    with contextlib.redirect_stdout(sys.stderr):
        return results.write(args.output)


if __name__ == "__main__":
    raise SystemExit(main())