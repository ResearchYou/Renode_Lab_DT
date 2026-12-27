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
def test_a_statement_names_the_budget_the_pace_rule_and_one_run(level, path):
    text = " ".join((ROOT / path).read_text().split())
    assert f"may use {grade.CPU_BUDGET_S[level]:.0f} s of processor time" in text
    assert "before half of its virtual time fails" in text and "at half or later is not judged" in text
    assert "**one** run of" in text and "two runs" not in text and "two new seeds" not in text
