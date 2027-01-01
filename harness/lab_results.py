#!/usr/bin/env python3
"""The checks of each level and how one run becomes results.json and report.html.

The verdicts come from judge.py (levels 2 and 3) and judge4.py (level 4), which read only evidence the
simulator wrote. Used by run_lab.py, which returns labkit's exit code: 0 pass, 1 fail, 3 void.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, "/opt/labkit")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import judge  # noqa: E402
import judge4  # noqa: E402
import token_script as ts  # noqa: E402
import token_script2 as ts2  # noqa: E402
import token_script4 as ts4  # noqa: E402
from labkit import Results, completion  # noqa: E402

SCENARIO_ID = "yubikey"
# Simulated time. A token that waits 10 ms before each answer must pass, whatever else it does as slowly
# as the reference; 25 % on top (docs/INSTRUCTOR.md, "Limits and margins").
POWER_ON_S = 0.25       # level 3: each of the three power-ups
SESSION_2_S = 0.5       # level 2: the one power-up
SESSION_S = 2.5         # level 4: the whole session
COMPLETES = {"id": completion.CHECK_ID, "title": completion.TITLE, "group": "robustness"}

SECURITY = {"REPLAY_NEXT_SEQ", "REPLAY_DISTANCE_2", "REPLAY_SAME_SEQ", "REPLAY_NO_TOUCH",
            "REPLAY_STALE", "REPLAY_IN_WINDOW", "RING_HOLDS_EIGHT", "RING_ORDER",
            "LAST_EIGHT_REFUSED", "RING_FORGETS_NINTH", "DRAWN_REPLAYS"}
ROBUSTNESS = {"BAD_CRC_REPLAY", "UNKNOWN_CMD", "BAD_CRC_UNKNOWN_CMD", "BAD_GUARD",
              "STATE_IN_FLASH", "ALWAYS_A_COPY", *judge4.CUT_CHECKS.values()}
EFFICIENCY = {"FLASH_PROGRAM", "FLASH_WEAR"}

# These requests come after a power cut and are answered from the state before it.
AFTER_CUT = {
    "LOW_NONCE_NOT_FULL":
        "the first printed request after the first power cut: its counter follows the one "
        "before the cut, and the ring is known to hold only 4 pairs",
    "REPLAY_DISTANCE_2": "a replay of a pair accepted before the first power cut",
    "REPLAY_SAME_SEQ":
        "a replay of a pair accepted before the first power cut, under the same sequence number",
    "REPLAY_STALE":
        "the first printed request after the second power cut: older than all 8 pairs from before it",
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
HINTS_2 = {
    "REPLAY_NEXT_SEQ": "What makes two requests the same one? (docs/hints-l2.md, hint 2)",
    "REPLAY_DISTANCE_2": "How many accepted pairs does your token remember? (docs/hints-l2.md, hint 3)",
    "REPLAY_SAME_SEQ": "How many accepted pairs does your token remember? (docs/hints-l2.md, hint 3)",
    "REPLAY_IN_WINDOW": "How many accepted pairs does your token remember? (docs/hints-l2.md, hint 3)",
    "RING_HOLDS_EIGHT": "This is the oldest of the last 8 pairs. Which one does a new pair replace? "
                        "(docs/hints-l2.md, hint 3)",
    "RING_FORGETS_NINTH": "This pair was accepted before the last 8 and its nonce is not the lowest. "
                          "(docs/hints-l2.md, hint 3)",
    "REPLAY_STALE": "One below the lowest nonce of a full ring. (docs/hints-l2.md, hint 4)",
    "STALE_BOUNDARY": "Exactly the lowest nonce of a full ring: not lower than it. (docs/hints-l2.md, hint 4)",
    "LOW_NONCE_SEVEN_PAIRS": "The ring holds 7 pairs: it is not full. (docs/hints-l2.md, hint 4)",
    "NONCE_NEW_CHALLENGE": "A pair is the nonce and the challenge. (docs/hints-l2.md, hint 2)",
    "NONCE_LAST_BYTE": "The challenge has 32 bytes. (docs/hints-l2.md, hint 2)",
    "REPLAY_NO_TOUCH": "Two rules are broken here. Which one comes first? (docs/hints-l2.md, hint 5)",
    "DRAWN_REPLAYS": "A drawn replay repeats a pair in your ring. Counting the requests cannot tell "
                     "you where it is. (docs/hints-l2.md, hint 2)",
}
HINTS_4 = {
    "CUT_FIRST_WORD": "The slot is no longer blank and holds no valid record. Which slot comes next?",
    "CUT_MID_RECORD": "The torn record is not valid. Is the record before it still there?",
    "CUT_LAST_WORD": "The torn record is not valid. Is the record before it still there?",
    "CUT_TWICE": "What does your boot do with the only good record before the first request? "
                 "(docs/hints-l4.md, hint 3)",
    "CUT_IN_ERASE": "Which record is safe while a sector is being erased? (docs/hints-l4.md, hint 4)",
    "CUT_AFTER_ERASE": "The new record is not written yet. Where is the old one? (docs/hints-l4.md, "
                       "hint 4)",
    "CUT_NEW_SECTOR": "A torn record lies where the new one was to go. Where does your token go on "
                      "with after power-on? (docs/hints-l4.md, hint 5)",
    "CUT_OTHER_SECTOR": "Which sector does your token go on with after power-on? (docs/hints-l4.md, "
                        "hint 5)",
    "CUT_BACK_AGAIN": "The newest record is no longer the last one in the flash. How does your boot "
                      "find it? (docs/hints-l4.md, hint 5)",
    "ALWAYS_A_COPY": "Write the new record before you give up the old one (docs/hints-l4.md, hint 4).",
    "FLASH_PROGRAM": "Write each record to a blank slot, with record_write().",
    "FLASH_WEAR": "A sector may be erased only when it has no blank slot left, or when the other sector has none "
                  "(docs/hints-l4.md, hint 3).",
}


@dataclass(frozen=True)
class Level:
    title: str
    names: tuple[str, ...]
    starter_fails: frozenset[str]       # scenario.yaml lists the rest as the level's baseline
    resc: str
    planned_s: float
    trusted: tuple[str, str]            # the log of the trusted node and what its lines start with
    see: str = "How the run is graded"

    def rows(self) -> list[dict[str, Any]]:
        return [COMPLETES] + [{"id": n.lower(), "title": n, "group": check_group(n)} for n in self.names]

    def baseline(self) -> list[str]:
        return [COMPLETES["id"]] + [n.lower() for n in self.names if n not in self.starter_fails]


MOCK_HOST = ("renode.log", r"\S+ \[INFO\] mockUsb: MOCK_USB_HOST: ")
LEVELS = {
    2: Level("YubiKey level 2.1: a token that refuses requests it has seen",
             ts2.LABELS + (ts2.DRAWN_CHECK,),
             frozenset({"REPLAY_NEXT_SEQ", "REPLAY_DISTANCE_2", "REPLAY_SAME_SEQ", "REPLAY_STALE",
                        "REPLAY_IN_WINDOW", "RING_HOLDS_EIGHT", "DRAWN_REPLAYS"}),
             "level2.resc", SESSION_2_S, MOCK_HOST),
    3: Level("YubiKey level 3: challenge-response token that survives a power cut", judge.CHECK_NAMES,
             frozenset({"REPLAY_DISTANCE_2", "REPLAY_SAME_SEQ", "REPLAY_STALE",
                        "REPLAY_IN_WINDOW", "RING_ORDER", "STATE_IN_FLASH", "FLASH_PROGRAM",
                        "FLASH_WEAR", "DRAWN_REPLAYS"}), "level3.resc", judge.DUMPS * POWER_ON_S, MOCK_HOST),
    4: Level("YubiKey level 4: a token that survives a power cut at any moment", judge4.CHECK_NAMES,
             frozenset({"CUT_TWICE", "CUT_IN_ERASE", "ALWAYS_A_COPY"}), "level4.resc", SESSION_S, ("bench.log", "")),
}


def check_group(name: str) -> str:
    if name in SECURITY:
        return "security"
    if name in ROBUSTNESS:
        return "robustness"
    if name in EFFICIENCY:
        return "efficiency"
    return "functional"


def hint(level: int, name: str, state_stored: bool) -> str:
    if level == 2:
        return HINTS_2.get(name, "")
    if level == 4:
        return HINTS_4.get(name, "")
    if name in FLASH_HINTS:
        return FLASH_HINTS[name]
    if name in AFTER_CUT:
        where = ("The state was in flash, so look at restore_state() (docs/hints.md, hints 5 "
                 "and 6)." if state_stored else
                 "The state was not in flash: start with persist_state() (docs/hints.md, "
                 "hint 3).")
        return f"This is {AFTER_CUT[name]}. {where}"
    return ""


def new_results(level: int) -> Results:
    results = Results(SCENARIO_ID, LEVELS[level].title, variant=f"level{level}")
    results.baseline(LEVELS[level].baseline())
    return results


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        raise judge.Void(f"evidence file {path.name} is missing") from error


def judge_2(results: Results, output: Path, _run_dir: Path, seed: int, _power_on_s: float = 0) -> list[judge.Verdict]:
    events = judge.host_events(read(output / "renode.log"))
    verdicts = judge.level2_verdicts(ts2.build(seed), events)
    used = judge.slowest_power_up(events, SESSION_2_S)
    if used is not None:
        results.metric("session: last answer", round(1000 * used, 3), unit="ms", group="timing",
                       target=f"<= {1000 * SESSION_2_S:g}")
    return verdicts


def judge_3(results: Results, output: Path, run_dir: Path, seed: int, power_on_s: float = POWER_ON_S) -> list[judge.Verdict]:
    requests, log = ts.build(seed), read(output / "renode.log")
    verdicts = judge.judge(requests, log, read(run_dir / "console.log"), read(run_dir / "flash_cr.log"))
    cuts = ts.cut_rows(requests)
    after = [[r.label.lower() for r in requests[cuts[0]:cuts[1]]],
             [r.label.lower() for r in requests[cuts[1]:]]]
    printed_number = {r.label: n for n, r in enumerate(
        [r for r in requests if r.drawn_after is None], 1)}
    for number, (row, checks) in enumerate(zip(cuts, after), 1):
        at = number * power_on_s
        label = requests[row - 1].label
        results.window(f"power cut {number}", at, at,
                       detail=f"after request {printed_number.get(label, row)} ({label})",
                       checks=[c for c in checks if c.upper() in AFTER_CUT])
    used = judge.slowest_power_up(judge.host_events(log), power_on_s)
    if used is not None:
        results.metric("slowest power-up: last answer", round(1000 * used, 3), unit="ms", group="timing",
                       target=f"<= {1000 * power_on_s:g}")
    erases = judge.erases(judge.control_writes(read(run_dir / "flash_cr.log")))
    results.metric("most erases in one power-up", max(erases), group="efficiency",
                   target=f"<= {judge.ERASES_PER_POWER_UP}")
    return verdicts


def judge_4(results: Results, _output: Path, run_dir: Path, seed: int, _power_on_s: float = 0) -> list[judge.Verdict]:
    rows, log = ts4.build(seed), read(run_dir / "bench.log")
    verdicts = judge4.judge(rows, log)
    parsed = judge4.events(log, rows)
    cut = 0
    for event, after in zip(parsed, parsed[1:] + parsed[-1:]):
        if event.name == "CUT":
            cut += 1
            tag = event.fields["tag"]
            results.window(f"power cut {cut}", event.seconds, after.seconds, checks=[f"cut_{tag.lower()}"],
                           detail=f"{ts4.CUTS[tag]}, request {event.fields['row']}")
        elif event.name == "ERASE":
            results.event(event.seconds, "flash", f"erase of sector {event.fields['sector']}")
        elif event.name == "DONE":
            results.metric("session: last answer", round(1000 * event.seconds, 3), unit="ms",
                           group="timing", target=f"<= {1000 * SESSION_S:g}")
    return verdicts


def record_run(results: Results, level: int, output: Path, run_dir: Path, seed: int,
               power_on_s: float = POWER_ON_S) -> None:
    try:
        verdicts = {2: judge_2, 3: judge_3, 4: judge_4}[level](results, output, run_dir, seed, power_on_s)
    except Exception as error:  # noqa: BLE001 - whatever breaks the judge voids the run
        void(results, level, str(error) if isinstance(error, judge.Void) else f"the judge failed: {error!r}")
        return
    stored = all(v.passed for v in verdicts if v.name == "STATE_IN_FLASH")
    for v in verdicts:
        wrong = {} if v.passed else {"hint": hint(level, v.name, stored), "expected": v.expected,
                                     "actual": v.actual, "at": v.at, "see": LEVELS[level].see}
        results.check(v.name.lower(), v.name, v.passed, group=check_group(v.name), detail=v.detail, **wrong)


def ending(level: int, log_dir: Path, run: dict[str, Any]) -> completion.Completion:
    """Did the simulation reach its planned end? `run` is what run_renode returned.

    The trusted node logs its end when the planned time is over, also for a token that stopped
    answering: that token gets its red request checks, not one line that hides them.
    """
    name, prefix = LEVELS[level].trusted
    return completion.judge(run, [completion.TrustedLog(
        "mock host", log_dir / name, boot=prefix + r"SCRIPT rows=\d+", stamp=prefix + r"END t=(\d+)$",
        within_s=0.01)])


def void(results: Results, level: int, text: str) -> None:
    """The checks without a verdict are not judged, the run is void."""
    results.not_judged(LEVELS[level].rows(), "not judged")
    results.infrastructure_error(text)
