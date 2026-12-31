"""Each statement names every check of its level; no statement or hint holds a line of a
reference's code or names what the references wait or keep the grid with."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATEMENT = {1: "ide/problem/problem.md", 2: "levels/2/problem/problem.md"}
PRIMITIVES = ("k_poll", "k_msgq", "k_sem", "k_timer", "K_TIMEOUT_ABS", "k_event", "K_MSGQ", "K_SEM", "K_TIMER")


def checks(level):
    text = (ROOT / "scenario.yaml").read_text()
    return re.findall(r"  - ([a-z-]+)", re.search(rf"checks_level{level}:\n((?:  - [a-z-]+\n)+)", text)[1])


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
    missing = [c for c in checks(level) if f"`{c}`" not in text]
    assert missing == []


@pytest.mark.parametrize("level", [1, 2])
def test_no_line_of_a_reference(level):
    text = (ROOT / STATEMENT[level]).read_text() + (ROOT / f"docs/hints-l{level}.md").read_text()
    given = (code_lines(ROOT / "firmware/include/meter.h")
             | code_lines(ROOT / "levels/2/firmware/include/meter.h") | {"void app_run(void)"})
    sources = [*ROOT.glob("reference/*/src/*.c"), *ROOT.glob("reference/alternatives-l*/*/src/*.c")]
    assert [line for p in sources for line in code_lines(p) - given if line in text] == []


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_names_no_primitive_of_a_reference(level):
    text = (ROOT / STATEMENT[level]).read_text()
    assert [p for p in PRIMITIVES if p in text] == []


@pytest.mark.parametrize("level", [1, 2])
def test_eight_hints_or_more_each_naming_a_check(level):
    text = (ROOT / f"docs/hints-l{level}.md").read_text()
    if level == 2:
        bodies = re.findall(r"^## Hint \d+\n(.*)", text, re.M)
        assert len(bodies) >= 8 and len(re.findall(r"^## Hint \d+", text, re.M)) <= 12
        assert all(re.match(r"\((all checks|`[a-z-]+`)", b) for b in bodies)
        return
    hints = re.split(r"\n(?=\d+\. )", text)[1:]
    assert len(hints) >= 8 and all(re.match(r"\d+\. \((all checks|`[a-z-]+`)", h) for h in hints)


@pytest.mark.parametrize("level", [1, 2])
def test_the_statement_says_what_the_twin_cannot_see(level):
    assert "for (;;);" in (ROOT / STATEMENT[level]).read_text()


@pytest.mark.parametrize("level,path", [(1, "ide/problem/problem.md"), (2, "levels/2/problem/problem.md")])
def test_a_statement_names_the_bench_cap_the_budget_the_jump_and_the_processor_seconds(level, path):
    text = " ".join((ROOT / path).read_text().split())
    import sys as _sys
    _sys.path.insert(0, str(ROOT / "trusted/tools"))
    import grade
    assert f"may use {grade.CPU_BUDGET_S[level]:.0f} s of processor time" in text
    assert "more than 2 000 000 instructions in 100 ms" in text
    assert "jumps to an address where the chip has neither RAM nor flash; the report names the address" in text
    assert "before half of its 30 virtual seconds fails" in text and "Stopped at half or later, it is not judged" in text
    assert ("14.2 s" if level == 1 else "12.5 s") in text
