"""Each statement names every check of its level and gives them in the table's order; no statement
or hint holds a line of a reference's node or names what the references wait with."""
import re

import pytest

from conftest import ROOT

import table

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
