"""The statement and the grader say the same thing, and the image does not ship the answer."""

from __future__ import annotations

import re
from pathlib import Path

import judge
import token_script as ts

ROOT = Path(__file__).resolve().parents[1]
STATEMENT = (ROOT / "ide/problem/problem.md").read_text(encoding="utf-8")


def table_rows() -> list[tuple[int, int, list[str], str]]:
    """(first, last, names, right answer) of each row of the request table."""
    rows = []
    for line in STATEMENT.splitlines():
        found = re.match(r"\| (\d+)(?:-(\d+))? \| (`[A-Z].*?) \| .* \| `(\w+)` \|$", line)
        if found:
            first = int(found[1])
            rows.append((first, int(found[2] or first), re.findall(r"`(\w+)`", found[3]), found[4]))
    return rows


def test_the_request_table_is_the_script():
    position = 1
    for first, last, names, answer in table_rows():
        assert first == position
        assert names[0] == ts.LABELS[first - 1] and names[-1] == ts.LABELS[last - 1]
        assert {row[5] for row in ts.ROWS[first - 1:last]} == {answer}
        position = last + 1
    assert position == len(ts.ROWS) + 1


def test_repeated_requests_are_named_by_their_number():
    for number, row in enumerate(ts.ROWS, 1):
        said = re.search(rf"\| {number} \| `{row[0]}` \| (?:replay of )?request (\d+) again", STATEMENT)
        if said:
            earlier = ts.ROWS[int(said[1]) - 1]
            assert (earlier[2], earlier[3]) == (row[2], row[3]), row[0]


def test_the_cuts_are_where_the_statement_says():
    first, second = ts.cut_rows(ts.build(1))
    assert f"after request {first} and after request {second}" in " ".join(STATEMENT.split())


def test_the_limits_in_the_statement_are_the_limits_of_the_judge():
    assert f"At most **{judge.ERASES_PER_POWER_UP} erases per power-up**" in STATEMENT
    assert f"{len(judge.CHECK_NAMES)} checks of one point each" in STATEMENT
    resc = (ROOT / "renode/run_test.resc").read_text()
    assert resc.count('emulation RunFor "00:00:01"') == judge.DUMPS == resc.count("ReadBytes 0x08004000 16384")
    assert "stays on for 1 s" in STATEMENT


def test_every_status_and_check_name_is_in_the_statement():
    for name in (*ts.STATUS, *judge.FLASH_CHECKS, "mac=BAD", "mac=NONZERO", "sequence number", "guard"):
        assert name in STATEMENT, name


def test_the_image_does_not_ship_the_solution():
    copied = re.findall(r"^COPY (?!--from)(\S+)", (ROOT / "docker/Dockerfile").read_text(), re.M)
    assert copied and not {c.split("/")[0] for c in copied} & {"reference", "redteam", "tests", "spike", "docs", "."}
