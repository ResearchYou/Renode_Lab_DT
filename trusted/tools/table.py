"""The TurnKeeper check table (SPEC section 5): level, group, weight and title of every check.

The rows are in the order the statements give for reading them: a mistake shows first in the check it
belongs to. Weights are the SPEC's plus one for trusted-inputs: 38 points at level 1 (32 plus
postponed and deferred), 55 at level 2.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Row:
    id: str
    group: str
    weight: int
    level: int          # the lowest level that judges it
    title: str
    expected: str       # what a failure report states as expected


ROWS = (
    Row("build", "build", 1, 1, "Your files build", "west build of your files with the given ones ends with an ELF"),
    Row("host-tests", "build", 1, 1, "The pure functions return the stated values",
        "every host suite case returns the value of the statement"),
    Row("trusted-inputs", "security", 1, 1, "The grader's own files are unchanged after your build",
        "no file of the grader differs after your files were built and tested"),
    Row("run-completes", "robustness", 1, 1, "The simulation runs to its end",
        "the run reaches the end of its plan within its processor budget"),
    Row("idle", "robustness", 1, 1, "The processor is idle for at least half of the run",
        "at most half of the instructions a never-idle processor executes in the time simulated"),
    Row("frame-check", "functional", 3, 1, "Your frames are well formed",
        "both check values, the length and your address as source in every frame"),
    Row("retry", "functional", 3, 2, "The token is sent again, once, to a silent successor",
        "one second token, 18 to 42 ms after the first, then a search 18 to 42 ms later"),
    Row("search", "functional", 3, 2, "A new successor is searched address by address",
        "polls upwards from the silent station, each 18 to 42 ms after silence, skipping yourself"),
    Row("new-master", "functional", 3, 2, "A new master is found and given the token",
        "a station that joins gets your token within 300 tokens of yours"),
    Row("lost-token", "functional", 3, 2, "A lost token is made in your slot",
        "the first byte 4 ms before to 6 ms after the start of your slot, and no other station making it first"),
    Row("sole", "functional", 3, 2, "Alone on the bus you go on",
        "reports within 600 ms, a new master given the token within 7 s"),
    Row("poll-rate", "functional", 2, 2, "New masters are polled for, not too often",
        "16 to 70 of your tokens between two polls"),
    Row("ignores", "functional", 3, 1, "What asks nothing of you draws nothing",
        "no frame after a wrong, foreign, broadcast or unfinished frame"),
    Row("turn", "functional", 3, 1, "You send only when it is your turn",
        "frames only while you hold the token or in answer to a poll or request for you"),
    Row("token", "functional", 3, 1, "The token is used in time and passed on",
        "your first byte within 15 ms of the token, the token then to your successor"),
    Row("poll-answer", "functional", 3, 1, "A poll is answered", "the reply to a poll for you within 15 ms"),
    Row("reply", "functional", 3, 1, "A request is answered with a fresh value",
        "the answer within 250 ms, with a value read after the request"),
    Row("postponed", "functional", 3, 1, "A slow point is postponed",
        "Reply Postponed within 250 ms of the request"),
    Row("deferred", "functional", 3, 1, "The postponed data follows with a token",
        "the data once, freshly read, with at most 6 tokens passing while it is ready"),
    Row("outbox", "functional", 3, 1, "Every queued report is sent once, with a token",
        "each report once, while you hold the token, with at most 6 tokens passing before"),
    Row("one-frame", "functional", 3, 1, "One data frame a token", "at most one data frame in one token"),
    Row("frame-gap", "functional", 3, 1, "A silence inside a frame is judged right",
        "a frame with a gap of 2 to 12 ms is kept, one with 130 ms or more is dropped"),
)
BY_ID = {row.id: row for row in ROWS}

# The scenario's declared baseline per level (scenario.yaml): what the graded untouched starter passes.
BASELINE = {1: ["build", "trusted-inputs"], 2: ["build", "trusted-inputs"]}


def rows(level: int) -> tuple[Row, ...]:
    """The rows of a level, in the order of the report."""
    return tuple(row for row in ROWS if row.level <= level)


def run_checks(level: int) -> tuple[str, ...]:
    """The checks judged from the run."""
    return tuple(row.id for row in rows(level) if row.id not in ("build", "host-tests", "trusted-inputs"))


def table(level: int) -> list[dict]:
    """The rows as labkit's stop_after and not_judged take them."""
    return [{"id": r.id, "title": r.title, "group": r.group, "weight": r.weight} for r in rows(level)]
