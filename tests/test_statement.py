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
    requests = ts.build(1)
    printed = [r for r in requests if r.drawn_after is None]
    numbers = [n for n, r in enumerate(printed, 1) if r.cut_after]
    assert numbers == [6, 20]
    assert f"after request {numbers[0]} and after request {numbers[1]}" in " ".join(STATEMENT.split())


def test_the_limits_in_the_statement_are_the_limits_of_the_judge():
    assert f"At most **{judge.ERASES_PER_POWER_UP} erases per power-up**" in STATEMENT
    assert f"{len(lab_results.LEVELS[3].rows())} checks of one point each" in STATEMENT
    resc = (ROOT / "harness/renode/level3.resc").read_text()
    assert resc.count(f'emulation RunFor "{format_duration(lab_results.POWER_ON_S)}"') == judge.DUMPS == resc.count("ReadBytes 0x08004000 16384")
    assert f"stays on for {lab_results.POWER_ON_S:g} s" in STATEMENT
    assert (f"passes {len(lab_results.LEVELS[3].baseline())} or a few more, by the draw;"
            in " ".join(STATEMENT.split()))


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


@pytest.mark.parametrize("text", [STATEMENT, LEVEL_2, LEVEL_4], ids=["level3", "level2", "level4"])
def test_the_statement_says_how_a_run_ends(text):
    plain = " ".join(text.split())
    assert ("A run also ends at once, and fails, when your code jumps to an address where the chip has "
            "neither RAM nor flash; the report names the address.") in plain
    # No trusted line and no pace mark says how far a run stopped at its budget had come, so the kit blames the
    # firmware at any time (completion.judge): the statement must not promise that such a run is repeated.
    assert "less than half" not in plain and "repeats" not in plain


@pytest.mark.parametrize("text", [STATEMENT, LEVEL_2, LEVEL_4], ids=["level3", "level2", "level4"])
def test_the_statements_name_no_internal_document_or_tag(text):
    for word in ("SPEC", "yk19", "LEVEL4.md", "docs/", "INSTRUCTOR", "MEASUREMENTS"):
        assert word not in text


@pytest.mark.parametrize("script", ["level2.resc", "level3.resc"])
def test_the_banks_the_board_does_not_have_are_unregistered(script):
    lines = (ROOT / "harness/renode" / script).read_text().splitlines()
    platform = next(i for i, line in enumerate(lines) if "stm32f4_discovery-kit.repl" in line)
    for bank in ("fsmcBank1", "rom1", "rom2"):
        line = f"sysbus Unregister sysbus.{bank}"
        assert line in lines and lines.index(line) > platform
    assert "stm32f4_discovery-kit.repl" not in (ROOT / "harness/renode/level4.repl").read_text()


@pytest.mark.parametrize("script", ["level2.resc", "level3.resc"])
def test_the_reset_macro_fills_all_the_ram_renode_has(script):
    """stm32f4.repl maps 256 KiB of SRAM; state left in the half the chip does not have would survive the power cut."""
    macro = (ROOT / "harness/renode" / script).read_text().split("macro reset")[1].split('"""')[1]
    for address in ("ram_a5_128k.bin 0x20000000", "ram_a5_128k.bin 0x20020000", "ccm_a5_64k.bin 0x10000000"):
        assert macro.count(f"sysbus LoadBinary @/tmp/yk-run/{address}") == 1


RULE = ("A sector may be erased only when it has no blank slot left, or when the other sector "
        "has none")


def test_the_rule_of_erasing_is_the_same_in_the_statement_grader_and_hints():
    hints = (ROOT / "docs/hints-l4.md").read_text(encoding="utf-8")
    lab = (ROOT / "harness/lab_results.py").read_text(encoding="utf-8")
    instructor = (ROOT / "docs/INSTRUCTOR.md").read_text(encoding="utf-8")
    for name, text in (("level 4 statement", LEVEL_4), ("harness/lab_results.py", lab),
                       ("docs/INSTRUCTOR.md", instructor), ("docs/hints-l4.md", hints)):
        assert RULE in " ".join(text.split()), name


def test_the_diagram_of_the_flash_is_the_layout_of_the_firmware():
    main = (ROOT / "firmware-l4/main.c").read_text(encoding="utf-8")
    header = (ROOT / "firmware-l4/stm32f4.h").read_text(encoding="utf-8")
    protocol = (ROOT / "firmware-l4/token_protocol.h").read_text(encoding="utf-8")

    def number(pattern: str, text: str) -> int:
        found = re.search(pattern, text)
        assert found, pattern
        return int(found.group(1), 0)

    sector_1 = number(r"#define FLASH_SECTOR_1_ADDR\s+(0x[0-9A-Fa-f]+)UL", header)
    sector_2 = number(r"#define FLASH_SECTOR_2_ADDR\s+(0x[0-9A-Fa-f]+)UL", header)
    sector_size = number(r"#define FLASH_SECTOR_SIZE\s+(0x[0-9A-Fa-f]+)UL", header)
    window = number(r"#define TOKEN_REPLAY_WINDOW\s+(\d+)u", protocol)
    pair_words = number(r"#define RECORD_PAIR_WORDS\s+(\d+)U", main)
    record = re.search(r"#define RECORD_WORDS\s+\((\d+)U \+ \(TOKEN_REPLAY_WINDOW \* "
                       r"RECORD_PAIR_WORDS\) \+ (\d+)U\)", main)
    assert record, "RECORD_WORDS"
    record_words = int(record.group(1)) + window * pair_words + int(record.group(2))
    slots = sector_size // (record_words * 4)
    assert f", {record_words} words." in " ".join(LEVEL_4.split())
    assert f"`RECORD_SLOTS` is {2 * slots} in all" in " ".join(LEVEL_4.split())
    diagram = " ".join(LEVEL_4.split())
    assert f"sector 1 0x{sector_1:08X} slots 0..{slots - 1} ({slots} slots)" in diagram
    assert f"sector 2 0x{sector_2:08X} slots {slots}..{2 * slots - 1} ({slots} slots)" in diagram
