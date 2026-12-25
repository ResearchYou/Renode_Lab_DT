"""The statement and the grader say the same thing, and the image does not ship the answer."""

from __future__ import annotations

import re
from pathlib import Path

import judge
import judge4
import lab_results
import pytest
import token_script as ts
import token_script2 as ts2
import token_script4 as ts4
from labkit.resc import format_duration

ROOT = Path(__file__).resolve().parents[1]
STATEMENT = (ROOT / "ide/problem/problem.md").read_text(encoding="utf-8")
LEVEL_2 = (ROOT / "ide/problem-l2/problem.md").read_text(encoding="utf-8")
LEVEL_4 = (ROOT / "ide/problem-l4/problem.md").read_text(encoding="utf-8")


def table_rows(text: str = STATEMENT) -> list[tuple[int, int, list[str], str]]:
    """(first, last, names, right answer) of each row of the request table."""
    rows = []
    for line in text.splitlines():
        found = re.match(r"\| (\d+)(?:-(\d+))? \| (`[A-Z].*?) \| .* \| `(\w+)` \|$", line)
        if found:
            first = int(found[1])
            rows.append((first, int(found[2] or first), re.findall(r"`(\w+)`", found[3]), found[4]))
    return rows


@pytest.mark.parametrize("text, script", [(STATEMENT, ts), (LEVEL_2, ts2)])
def test_the_request_table_is_the_script(text, script):
    position = 1
    for first, last, names, answer in table_rows(text):
        assert first == position
        assert names[0] == script.LABELS[first - 1] and names[-1] == script.LABELS[last - 1]
        assert {row[5] for row in script.ROWS[first - 1:last]} == {answer}
        position = last + 1
    assert position == len(script.ROWS) + 1


@pytest.mark.parametrize("text, script", [(STATEMENT, ts), (LEVEL_2, ts2)])
def test_repeated_requests_are_named_by_their_number(text, script):
    for number, row in enumerate(script.ROWS, 1):
        said = re.search(rf"\| {number} \| `{row[0]}` \| (?:replay of )?request (\d+) again", text)
        if said:
            earlier = script.ROWS[int(said[1]) - 1]
            assert (earlier[2], earlier[3]) == (row[2], row[3]), row[0]


def test_the_cuts_are_where_the_statement_says():
    first, second = ts.cut_rows(ts.build(1))
    assert f"after request {first} and after request {second}" in " ".join(STATEMENT.split())


def test_the_limits_in_the_statement_are_the_limits_of_the_judge():
    assert f"At most **{judge.ERASES_PER_POWER_UP} erases per power-up**" in STATEMENT
    assert f"{len(lab_results.LEVELS[3].rows())} checks of one point each" in STATEMENT
    resc = (ROOT / "harness/renode/level3.resc").read_text()
    assert resc.count(f'emulation RunFor "{format_duration(lab_results.POWER_ON_S)}"') == judge.DUMPS == resc.count("ReadBytes 0x08004000 16384")
    assert f"stays on for {lab_results.POWER_ON_S:g} s" in STATEMENT
    assert f"passes {len(lab_results.LEVELS[3].baseline())};" in STATEMENT


def test_every_status_and_check_name_is_in_the_statement():
    for name in (*ts.STATUS, *judge.FLASH_CHECKS, "mac=BAD", "mac=NONZERO", "sequence number", "guard"):
        assert name in STATEMENT, name


def test_the_image_does_not_ship_the_solution():
    _, seeds, image = (ROOT / "docker/Dockerfile").read_text().split("\nFROM ")
    copied = re.findall(r"^COPY (?!--from)(\S+)", seeds + image, re.M)
    assert copied and not {c.split("/")[0] for c in copied} & {"reference", "redteam", "tests", "spike", "docs", "."}
    # The level 4 starter solves level 3, so it stays in the first stage.
    assert "l2" not in image and "l4" not in image and re.findall(r"^COPY (\S+)", image, re.M) == [
        "docker/scripts/entrypoint.sh", "harness/", "--from=seeds", "--from=seeds"]


def test_the_harness_is_closed_to_the_participant():
    assert "chmod -R go-rwx /workspace/harness" in (ROOT / "docker/Dockerfile").read_text()


def section(text: str, first: str, last: str) -> str:
    return text[text.index(f"## {first}"):text.index(f"## {last}")]


def test_both_levels_have_the_same_protocol():
    assert section(STATEMENT, "The protocol", "The requests") == section(LEVEL_4, "The protocol", "The requests")


def test_the_numbers_of_the_level_4_statement_are_those_of_the_script():
    text = " ".join(LEVEL_4.split())
    for seed in range(5):
        rows = ts4.build(seed)
        replays = sum(r.kind == "replay" for r in rows)
        assert f"sends {len(rows)} requests: {ts4.AUTHS} new AUTHs and {replays} replays" in text
        assert sum(len(r.cuts) for r in rows) == 13
    assert f"{ts4.AUTHS} records do not fit into the {2 * judge4.SLOTS} slots" in text
    assert f"AUTHs {ts4.FIRST_CUT} to 38" in text
    assert f"after AUTH {ts4.SECTOR_CUTS_FROM}, and again after AUTH {ts4.SECOND_ERASE_FROM}" in text
    assert f"| AUTH {ts4.OTHER_SECTOR_AT} |" in text and f"| AUTH {ts4.BACK_AGAIN_AT} |" in text
    assert f"{ts4.RECORD_WORDS} words" in text and "the first 1 KiB is blank" in text


def test_the_level_4_statement_names_every_check_and_limit():
    for name in judge4.CHECK_NAMES:
        assert f"`{name}`" in LEVEL_4, name
    total, passes = len(lab_results.LEVELS[4].rows()), len(lab_results.LEVELS[4].baseline())
    assert f"{total} checks of one point each" in LEVEL_4
    assert LEVEL_4.count(f"{passes} of {total} checks pass") == 1 and f"passes\n{passes};" in LEVEL_4
    assert f"The whole session has {lab_results.SESSION_S:g} s" in LEVEL_4
    assert f'RunFor "{format_duration(lab_results.SESSION_S)}"' in (ROOT / "harness/renode/level4.resc").read_text()


def test_both_scripts_let_the_trusted_node_log_its_end_and_leave_the_rest_to_the_kit():
    for level in lab_results.LEVELS.values():
        lines = (ROOT / "harness/renode" / level.resc).read_text().splitlines()
        assert lines[-1] in ("sysbus.mockUsb Finish", "sysbus.bench Finish") and "quit" not in lines


def test_the_numbers_of_the_level_2_statement_are_those_of_the_grader():
    total, passes = len(lab_results.LEVELS[2].rows()), len(lab_results.LEVELS[2].baseline())
    assert f"{passes} of {total} checks pass" in LEVEL_2 and f"{total} checks of one point each" in LEVEL_2
    assert f"**{len(ts2.ROWS)} request checks**" in LEVEL_2 and f"passes {passes};" in LEVEL_2
    assert f"The session has {lab_results.SESSION_2_S:g} s" in LEVEL_2
    assert f'RunFor "{format_duration(lab_results.SESSION_2_S)}"' in (ROOT / "harness/renode/level2.resc").read_text()
