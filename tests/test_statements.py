"""Each statement names every check of its level; no statement or hint holds a line of a
reference's code or names what the references supervise or rest with."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATEMENT = {1: "ide/problem/problem.md", 2: "levels/2/problem/problem.md"}
PRIMITIVES = ("k_timer", "K_MSEC", "k_cpu_idle", "irq_lock", "k_sleep", "k_sem", "K_NO_WAIT")


def checks(level):
    text = (ROOT / "scenario.yaml").read_text()
    return re.findall(r"  - ([a-z0-9-]+)", re.search(rf"checks_level{level}:\n((?:  - [a-z0-9-]+\n)+)", text)[1])


def code_lines(path):
    """Lines of code long enough to be an answer: no comments, includes or braces."""
    out = set()
    for line in path.read_text().splitlines():
        line = line.strip()
        if len(line) >= 16 and not line.startswith(("/*", "*", "#", "//")):
            out.add(line)
    return out


@pytest.mark.parametrize("level", [1, 2])
def test_every_check_is_named(level):
    text = (ROOT / STATEMENT[level]).read_text()
    assert [c for c in checks(level) if f"`{c}`" not in text] == []


@pytest.mark.parametrize("level", [1, 2])
def test_no_line_of_a_reference(level):
    text = (ROOT / STATEMENT[level]).read_text() + (ROOT / f"docs/hints-l{level}.md").read_text()
    given = code_lines(ROOT / "firmware/include/watch.h")
    sources = [*ROOT.glob("reference/*/src/*.c"), *ROOT.glob("reference/alternatives-l*/*/src/*.c")]
    assert sources
    assert [line for p in sources for line in code_lines(p) - given if line in text] == []


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_names_no_primitive_of_a_reference(level):
    text = (ROOT / STATEMENT[level]).read_text()
    assert [p for p in PRIMITIVES if p in text] == []


@pytest.mark.parametrize("level", [1, 2])
def test_eight_hints_or_more_each_naming_a_check(level):
    text = (ROOT / f"docs/hints-l{level}.md").read_text()
    hints = re.split(r"\n(?=## Hint \d+\n)", text)[1:]
    assert len(hints) >= 8 and all(re.match(r"## Hint \d+\n\((all checks|`[a-z-]+`)\)", h) for h in hints)


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_says_what_the_twin_cannot_see(level):
    assert "MPU" in (ROOT / STATEMENT[level]).read_text()
