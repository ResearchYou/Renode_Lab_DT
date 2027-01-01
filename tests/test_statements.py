"""Every frame example of the statements is a frame of the model, byte for byte."""
import re
from pathlib import Path

import corridor
import grade
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("level,types", [(2, {1, 5}), (3, {1, 2, 3, 4, 5})])
def test_the_worked_frames_of_a_statement_parse(level, types):
    text = (ROOT / f"levels/{level}/problem/problem.md").read_text()
    frames = [bytes.fromhex(h) for h in re.findall(r"`((?:[0-9a-f]{2} ){5,}[0-9a-f]{2})`", text)]
    parsed = [corridor.parse_frame(f) for f in frames]
    assert all(p is not None for p in parsed), frames
    assert {p[1] for p in parsed} == types


@pytest.mark.parametrize("level", [2, 3])
def test_hints_name_a_check_each(level):
    text = (ROOT / f"docs/hints-l{level}.md").read_text()
    hints = re.split(r"\n(?=\d+\. )", text)[1:]
    assert len(hints) >= 8 and all(re.match(r"\d+\. \((all checks|`[a-z-]+`)", h) for h in hints)


@pytest.mark.parametrize("level,path", [(1, "ide/problem/problem.md"), (2, "levels/2/problem/problem.md"),
                                        (3, "levels/3/problem/problem.md")])
def test_a_statement_names_the_busy_limit_the_budget_and_one_run(level, path):
    text = " ".join((ROOT / path).read_text().split())
    assert f"may use {grade.CPU_BUDGET_S[level]:.0f} s of processor time" in text
    assert f"busy more than {grade.BUSY_LIMIT:.0%}".replace("%", " %") in text
    assert "A run stopped at this limit fails when your firmware used it up: no look was reached" in text
    assert "busy for more than half of the time, or the run got stuck later in a loop that never sleeps" in text
    assert "Otherwise it is not judged" in text
    assert "**one** run of" in text and "two runs" not in text and "two new seeds" not in text


def rules(path):
    lines = (ROOT / path).read_text().splitlines()
    return {m[1]: line for line in lines if (m := re.match(r"\| (R\d+) \|", line))}


def test_every_level_gives_its_rules_in_full():
    """A participant of level 3 has only that statement: a rule is never `as at level 1`."""
    one, two, three = (rules(p) for p in ("ide/problem/problem.md", "levels/2/problem/problem.md",
                                          "levels/3/problem/problem.md"))
    assert list(one) == [f"R{n}" for n in range(1, 8)]
    assert list(two) == [f"R{n}" for n in (*range(1, 11), 13, 14)]
    assert list(three) == [f"R{n}" for n in range(1, 15)]
    assert all(three[r] == two[r] for r in two)
    assert not any("(level 1)" in line for line in three.values())


def test_the_clearance_example_is_right():
    text = (ROOT / "ide/problem/problem.md").read_text()
    width, clearance = map(int, re.search(r"Example: (\d+) mm take 6 s on the street, so (\d+) bench ms", text).groups())
    assert corridor.clearance_ms(width) == clearance


def test_the_slew_examples_are_right():
    text = " ".join((ROOT / "levels/2/problem/problem.md").read_text().split())
    found = re.findall(r"\(([+-]\d)\) (?:gives|is held at) ([+-]\d+) ppm", text)
    assert len(found) == 3
    assert all(corridor.slew_ppm(float(err)) == int(ppm) for err, ppm in found), found


def test_the_statement_says_which_cycles_are_not_judged():
    text = " ".join((ROOT / "levels/3/problem/problem.md").read_text().split())
    assert corridor.RECOVERY_CYCLES == corridor.PLAN_CHANGE_CYCLES == 2
    assert "from PREEMPT to two cycles and 500 ms after RELEASE" in text
    assert "to two new cycles and 100 ms after it" in text
