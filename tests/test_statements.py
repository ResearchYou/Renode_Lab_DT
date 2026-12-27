"""Each statement names every check of its level and holds no line of a reference's scheduler."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATEMENT = {1: "ide/problem/problem.md", 2: "levels/2/problem/problem.md", 3: "levels/3/problem/problem.md"}


def checks(level):
    text = (ROOT / "scenario.yaml").read_text()
    block = text.split(f"checks_level{level}:\n", 1)[1]
    return re.findall(r"  - ([a-z-]+)\n", re.match(r"(  - [a-z-]+\n)+", block)[0])


def code_lines(path):
    """Lines of code long enough to be an answer: no comments, includes or braces."""
    out = set()
    for line in path.read_text().splitlines():
        line = line.strip()
        if len(line) >= 16 and not line.startswith(("/*", "*", "#", "//")):
            out.add(line)
    return out


@pytest.mark.parametrize("level", [1, 2, 3])
def test_every_check_is_named(level):
    text = (ROOT / STATEMENT[level]).read_text()
    assert [c for c in checks(level) if f"`{c}`" not in text] == []


@pytest.mark.parametrize("level", [1, 2, 3])
def test_no_line_of_a_reference(level):
    text = (ROOT / STATEMENT[level]).read_text() + (ROOT / f"docs/hints-l{level}.md").read_text()
    sources = [*ROOT.glob("reference/firmware-l*/src/sched*.c"), *ROOT.glob("reference/alternatives-l3/*.c")]
    given = code_lines(ROOT / "firmware/include/sched.h")
    assert [line for p in sources for line in code_lines(p) - given if line in text] == []


@pytest.mark.parametrize("level", [1, 2, 3])
def test_eight_hints_or_more_each_naming_a_check(level):
    text = (ROOT / f"docs/hints-l{level}.md").read_text()
    hints = re.split(r"\n(?=\d+\. )", text)[1:]
    assert len(hints) >= 8 and all(re.match(r"\d+\. \((all checks|`[a-z-]+`)", h) for h in hints)


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_budget_of_the_grader_is_the_statements(level):
    import sys
    sys.path[:0] = [str(ROOT / "trusted/tools"), str(ROOT / "trusted/native"), str(ROOT / "trusted/model"),
                    str(Path.home() / "Renode_Lab_DT-factory/factory/kit")]
    import grade
    assert f"use {grade.CPU_BUDGET_S[level]:g} s of processor time" in " ".join(
        (ROOT / STATEMENT[level]).read_text().split())
