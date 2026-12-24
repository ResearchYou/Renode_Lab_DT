#!/usr/bin/env python3
"""Write /workspace/output/results.json and report.html for one run.

    lab_results.py --output /workspace/output --run-dir /tmp/yk-run --seed 7 \
        [--build-log /workspace/output/build.log] [--build-failed]

The verdicts come from judge.py, which reads only evidence the simulator wrote. Exits with
labkit's code: 0 pass, 1 fail, 3 void (the platform could not judge the run).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, "/opt/labkit")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import judge  # noqa: E402
import token_script as ts  # noqa: E402
from labkit import Results  # noqa: E402

SCENARIO_ID = "yubikey"
SCENARIO_TITLE = "YubiKey level 3: challenge-response token that survives a power cut"
VARIANT = "level3"

SECURITY = {"REPLAY_NEXT_SEQ", "REPLAY_DISTANCE_2", "REPLAY_SAME_SEQ", "REPLAY_NO_TOUCH",
            "REPLAY_STALE", "REPLAY_IN_WINDOW", "RING_HOLDS_EIGHT", "RING_ORDER"}
ROBUSTNESS = {"BAD_CRC_REPLAY", "UNKNOWN_CMD", "BAD_CRC_UNKNOWN_CMD", "BAD_GUARD",
              "STATE_IN_FLASH"}
EFFICIENCY = {"FLASH_PROGRAM", "FLASH_WEAR"}

# What the untouched starter fails; scenario.yaml lists the rest as `baseline`.
STARTER_FAILS = {"LOW_NONCE_NOT_FULL", "REPLAY_DISTANCE_2", "REPLAY_SAME_SEQ", "REPLAY_STALE",
                 "REPLAY_IN_WINDOW", "RING_ORDER", "STATE_IN_FLASH", "FLASH_PROGRAM",
                 "FLASH_WEAR"}

# These requests come after a power cut and are answered from the state before it.
AFTER_CUT = {
    "LOW_NONCE_NOT_FULL":
        "the first request after the first power cut: its counter follows the one before the "
        "cut, and the ring is known to hold only 4 pairs",
    "REPLAY_DISTANCE_2": "a replay of a pair accepted before the first power cut",
    "REPLAY_SAME_SEQ":
        "a replay of a pair accepted before the first power cut, under the same sequence number",
    "REPLAY_STALE":
        "the first request after the second power cut: older than all 8 pairs from before it",
    "REPLAY_IN_WINDOW": "a replay of a pair accepted before the second power cut",
    "RING_ORDER":
        "a replay of a pair from before the second power cut that is still among the last 8; "
        "after a restore, the oldest pair has to be the next one replaced",
}
FLASH_HINTS = {
    "STATE_IN_FLASH":
        "Save the state with persist_state() after every accepted AUTH (docs/hints.md, hint 3).",
    "FLASH_PROGRAM":
        "Flash can only be programmed once after an erase: write each record to a blank slot "
        "(docs/hints.md, hints 3 and 4).",
    "FLASH_WEAR":
        "An erase at every AUTH wears real flash out: append records to blank slots and erase "
        "only at boot or when the sector is full (docs/hints.md, hint 3).",
}


def check_id(name: str) -> str:
    return name.lower()


def check_group(name: str) -> str:
    if name in SECURITY:
        return "security"
    if name in ROBUSTNESS:
        return "robustness"
    if name in EFFICIENCY:
        return "efficiency"
    return "functional"


def check_hint(name: str, state_stored: bool) -> str:
    if name in FLASH_HINTS:
        return FLASH_HINTS[name]
    if name in AFTER_CUT:
        where = ("The state was in flash, so look at restore_state() (docs/hints.md, hints 5 "
                 "and 6)." if state_stored else
                 "The state was not in flash: start with persist_state() (docs/hints.md, "
                 "hint 3).")
        return f"This is {AFTER_CUT[name]}. {where}"
    return ""


def baseline_ids() -> list[str]:
    return [check_id(name) for name in judge.CHECK_NAMES if name not in STARTER_FAILS]


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        raise judge.Void(f"evidence file {path.name} is missing") from error


def record_all(results: Results, passed: bool | None, detail: str) -> None:
    for name in judge.CHECK_NAMES:
        results.check(check_id(name), name, passed, group=check_group(name), detail=detail)


def record_run(results: Results, output: Path, run_dir: Path, seed: int) -> None:
    try:
        verdicts = judge.judge(ts.build(seed), read(output / "renode.log"),
                               read(run_dir / "console.log"), read(run_dir / "flash_cr.log"))
    except Exception as error:  # noqa: BLE001 - whatever breaks the judge voids the run
        text = str(error) if isinstance(error, judge.Void) else f"the judge failed: {error!r}"
        record_all(results, None, "not judged")
        results.infrastructure_error(text)
        return
    stored = next(v.passed for v in verdicts if v.name == "STATE_IN_FLASH")
    for v in verdicts:
        results.check(check_id(v.name), v.name, v.passed, group=check_group(v.name),
                      detail=v.detail, hint="" if v.passed else check_hint(v.name, stored))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=Path("/workspace/output"))
    parser.add_argument("--run-dir", type=Path, default=Path("/tmp/yk-run"))
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--build-log", type=Path, default=None)
    parser.add_argument("--build-failed", action="store_true")
    args = parser.parse_args(argv)

    build_log = args.build_log if args.build_log and args.build_log.is_file() else None
    results = Results(SCENARIO_ID, SCENARIO_TITLE, variant=VARIANT)
    results.baseline(baseline_ids())
    results.build(not args.build_failed, log_path=build_log)
    if args.build_failed:
        record_all(results, False, "not run: firmware build failed")
    else:
        results.run_info(seed=args.seed)
        record_run(results, args.output, args.run_dir, args.seed)
        results.log("token UART", args.output / "token_uart.txt")
        results.log("Renode log", args.output / "renode.log")
    if build_log is not None:
        results.log("build.log", build_log)
    code = results.write(args.output)
    print({0: ">>> ALL TOKEN SECURITY CHECKS PASSED <<<",
           1: ">>> SOME CHECKS FAILED <<<",
           3: ">>> THE PLATFORM COULD NOT JUDGE THIS RUN; IT DOES NOT COUNT <<<"}[code])
    return code


if __name__ == "__main__":
    raise SystemExit(main())
