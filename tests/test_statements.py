"""Each statement names every check of its level and gives them in the table's order; no statement
or hint holds a line of a reference's node or names what the references wait with."""
import re
import sys
from pathlib import Path

import pytest

from conftest import ROOT

import bus
import table

sys.path.append(str(Path.home() / "Renode_Lab_DT-factory/factory/personas"))
from pace import typed_lines_by_file  # noqa: E402

STATEMENT = {1: "ide/problem/problem.md", 2: "levels/2/problem/problem.md"}
PRIMITIVES = ("k_poll", "k_msgq", "k_sem", "k_timer", "K_TIMEOUT_ABS", "k_event", "K_MSGQ", "K_SEM", "K_TIMER",
              "K_THREAD", "k_thread", "K_FOREVER", "k_msleep", "k_usleep", "k_uptime_ticks")
# The order in which the statement says to read, the first failing check of each wrong firmware flown.
FIRST = {1: {("turn", "ignores"): "ignores", ("reply", "frame-gap"): "reply",
             ("host-tests", "frame-check"): "host-tests"},
         2: {("lost-token",): "lost-token", ("deferred",): "deferred", ("sole",): "sole",
             ("outbox", "lost-token", "search", "poll-rate", "postponed", "deferred", "sole"): "search"}}


def checks(level):
    text = (ROOT / "scenario.yaml").read_text()
    return re.findall(r"  - ([a-z-]+)", re.search(rf"checks_level{level}:\n((?:  - [a-z-]+\n)+)", text)[1])


def reading_order(level):
    text = (ROOT / STATEMENT[level]).read_text()
    block = text[text.index("which to read first"):text.index("A red host suite")]
    return re.findall(r"^\d+\. `([a-z-]+)`", block, re.M)


def code_lines(path):
    """Lines of code long enough to be an answer: no comments, includes or braces."""
    out = set()
    for line in path.read_text().splitlines():
        line = line.strip()
        if len(line) >= 16 and not line.startswith(("/*", "*", "#", "//")):
            out.add(line)
    return out


@pytest.mark.parametrize("level", [1, 2])
def test_every_check_is_named_in_the_reading_order(level):
    assert reading_order(level) == checks(level) == [r.id for r in table.rows(level)]


@pytest.mark.parametrize("level", [1, 2])
def test_the_first_failing_check_is_the_mistakes_own(level):
    order = reading_order(level)
    for failing, own in FIRST[level].items():
        assert min(failing, key=order.index) == own


@pytest.mark.parametrize("level", [1, 2])
def test_no_line_of_a_reference(level):
    text = (ROOT / STATEMENT[level]).read_text() + (ROOT / f"docs/hints-l{level}.md").read_text()
    given = code_lines(ROOT / "firmware/include/turnkeeper.h") | {"void tk_run(void)"}
    sources = list(ROOT.glob("reference/firmware-l*/src/*.c"))
    assert len(sources) == 4
    assert [line for p in sources for line in code_lines(p) - given if line in text] == []


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_names_no_primitive_of_a_reference(level):
    text = (ROOT / STATEMENT[level]).read_text()
    assert [p for p in PRIMITIVES if p in text] == []


@pytest.mark.parametrize("level", [1, 2])
def test_eight_hints_or_more_each_naming_a_check(level):
    text = (ROOT / f"docs/hints-l{level}.md").read_text()
    hints = re.split(r"\n## Hint ", text)[1:]
    assert len(hints) >= 8
    known = set(checks(level)) | {"all checks"}
    for n, hint in enumerate(hints, 1):
        named = re.match(rf"{n}\n\(([^)]*)\)", hint)
        assert named and set(re.findall(r"`([a-z-]+)`", named[1]) or [named[1]]) <= known, n


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_says_what_the_twin_cannot_see_and_how_to_wait(level):
    text = (ROOT / STATEMENT[level]).read_text()
    assert "What this twin cannot see" in text and "K_NO_WAIT" in text
    assert "called from any thread" in text or level == 2


@pytest.mark.parametrize("level", [1, 2])
def test_no_line_of_a_statement_outside_a_table_is_longer_than_110(level):
    lines = (ROOT / STATEMENT[level]).read_text().splitlines()
    assert max(len(x) for x in lines if not x.startswith("|")) <= 110


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_numbers_match_the_models_constants(level):
    raw = (ROOT / STATEMENT[level]).read_text()
    text = " ".join(raw.split())
    assert "300.5 ms" in text and round(bus.SLOW_READ / 1000, 1) == 300.5
    assert f"at most {bus.V_OUTBOX_TOKENS} tokens" in text
    assert f"at most {bus.V_DEFERRED_TOKENS} tokens" in text
    assert bus.V_OUTBOX_TOKENS == bus.V_DEFERRED_TOKENS == 6
    if level == 1:
        assert "250 ms" in text and bus.REPLY_LIMIT == 250_000
        assert "At most six of your tokens may pass while a report is queued or a slow answer is ready" in text
        assert "15 ms" in text and bus.USE_LIMIT == 15_000
        assert "`0x80`..`0xFF`" in text and "`0x80`..`0xEF`" in text
        assert "20 and 90 ms" in text and "60 ms" in text
        assert "2 to 12 ms" in text and bus.KEEP_GAP == (2_000, 12_000)
        assert "130 to 200 ms" in text and bus.DROP_GAP == (130_000, 200_000)
        assert "50 s of processor time" in text and "up to 12.6 s" in text
    else:
        assert "150 s of processor time" in text and "up to 26.0 s" in text
    import grade
    assert f"busy more than {grade.BUSY_LIMIT:.0%}".replace("%", " %") in text
    assert "fails when your firmware used it up: no look was reached" in text
    assert "busy for more than half of the time (R17), or the run got stuck later in a loop that never sleeps, for example one of resets" in text
    assert "Otherwise it is not judged" in text
    assert "jumps to an address where the chip has neither RAM nor flash; the report names the address" in text
    assert "R17 still grades the whole run" in text


def test_the_statements_carry_the_glossary_and_the_sixteen_byte_limit():
    one = " ".join((ROOT / "ide/problem/problem.md").read_text().split())
    two = " ".join((ROOT / "levels/2/problem/problem.md").read_text().split())
    for word in ("BACnet is a standard protocol", "MS/TP (Master-Slave/Token-Passing)",
                 "CRC (cyclic redundancy check)", "reflected polynomial", "crc ^= byte"):
        assert word in one
    assert "A broadcast request is a request to address 255 and is ignored (R8)" in one
    assert "A frame for you carries at most 16 data bytes" in one
    assert "A longer one is never for you, whatever its address" in one and "deliver nothing" in one
    assert "are in level 1's statement" in two


def test_level_2_states_the_search_rule_once_and_the_work_example():
    text = " ".join((ROOT / "levels/2/problem/problem.md").read_text().split())
    assert "the first poll goes to the address after the silent station" in text
    assert "the last being the silent station itself" in text
    assert "15 polls at most before you are alone" in text
    assert "In the tables, the time a rule gives is what to aim at; the time window in its limit column is what the check accepts" in text
    assert "your address is 3 and your silent successor is 5" in text
    assert "polls 6, 7, ..., 15, 0, 1, 2, 4, 5" in text
    assert "Alone on the bus, keep the token: send no token frame to anybody" in text


R17 = ("| R17 | Your node waits without keeping the processor busy: it is idle for at least half of the run | "
       "the instructions executed are at most half of those a processor that is never idle executes in the time "
       "simulated | this lab's limit: a node that waits in blocking calls or sleeps uses a few percent, a loop that "
       "never sleeps 100 % | `idle` |")


@pytest.mark.parametrize("level", [1, 2])
def test_r17_rows_stay_word_for_word(level):
    assert R17 in (ROOT / STATEMENT[level]).read_text().splitlines()


@pytest.mark.parametrize("level", [1, 2])
def test_the_typed_lines_of_each_level_are_within_60_and_250(level):
    start = ROOT / ("firmware" if level == 1 else "levels/2/firmware")
    end = ROOT / f"reference/firmware-l{level}"
    typed = sum(typed_lines_by_file(start, end).values())
    assert 60 <= typed <= 250, (level, typed)
    print(f"level {level}: {typed} typed lines")
