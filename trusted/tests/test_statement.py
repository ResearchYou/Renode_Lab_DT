"""The participant statement: rendered text, its rules and its glossary."""
from __future__ import annotations

import re
import subprocess

import pytest
from conftest import ROOT


def rule(text: str, number: int) -> str:
    """The text of one numbered rule of the common statement."""
    start = text.index(f"\n{number}. **")
    end = text.find(f"\n{number + 1}. **", start + 1)
    return text[start:] if end < 0 else text[start:end]


def test_the_initial_0x300_fields_are_computed_from_the_reference_and_stated_in_rule_2():
    """The initial frame has the values the reference's gw_cluster_build gives on the host."""
    binary = ROOT / "trusted/tests/gw_cli"
    subprocess.run(["make", "-C", str(ROOT / "trusted/tests"), "-s", "gw_cli"], check=True)
    out = subprocess.run([str(binary)], input="B 0\n", capture_output=True, text=True,
                         check=True).stdout.split()
    assert out[0] == "B"
    # B SpeedValid DispSpeed SoC BattLow BrakeWarn PackPower timed_out
    table = dict(zip(("SpeedValid", "DispSpeed", "SoC", "BattLow", "BrakeWarn", "PackPower"),
                     (int(value) for value in out[1:7])))
    assert table == {"SpeedValid": 0, "DispSpeed": 0, "SoC": 0, "BattLow": 1,
                     "BrakeWarn": 0, "PackPower": 0}
    text = rule((ROOT / "ide/problem/problem.md").read_text(), 2)
    match = re.search(r"\*\*Before the first accepted frame of a source\*\*(.*?)(?:\n   - |\Z)",
                      text, re.S)
    assert match, "rule 2 needs a field-by-field sentence for the state before the first frame"
    sentence = match.group(1)
    for field, value in table.items():
        assert re.search(rf"`{field}`\s*\**{value}\b", sentence), (field, value, sentence)


STARTERS = {1: "firmware", 2: "firmware-l2", 3: "firmware-l3"}
RENDER = ROOT / "docker/scripts/render_statement.py"


def render(level: int, tmp_path) -> str:
    out = tmp_path / f"level{level}.md"
    subprocess.run([str(RENDER), str(level), str(ROOT / "ide/problem"), str(out)], check=True)
    return out.read_text()


def own_todo_markers(level: int) -> set[str]:
    markers = set()
    tree = ROOT / STARTERS[level]
    for path in sorted(tree.rglob("*")):
        if path.is_file() and path.suffix in (".c", ".h"):
            for body in re.findall(r"TODO\(([^)]*)\)", path.read_text()):
                later = re.search(r"level\s+(\d+)", body)
                if not (later and int(later.group(1)) > level):
                    markers.add(f"TODO({body})")
    return markers


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_rendered_statement_opens_with_what_is_the_levels_own(level, tmp_path):
    dockerfile = (ROOT / "docker/Dockerfile").read_text()
    assert "render_statement.py" in dockerfile
    text = render(level, tmp_path)
    own_at = text.index("### What you write at this level")
    given_at = text.index("### What is given and already works")
    graded_at = text.index("### What is graded")
    story_at = text.index("## Story")
    assert text.index("# VanGate") < own_at < given_at < graded_at < story_at
    own_section = text[own_at:given_at]
    markers = own_todo_markers(level)
    assert markers
    for marker in sorted(markers):
        assert marker in own_section, (level, marker)
    if level > 1:
        heading = f"## Given code from levels 1 to {level - 1}: already written, stays graded"
        assert heading in text
        lower = text[text.index(heading):]
        assert "you write" not in lower.lower()
        for lower_level in range(1, level):
            assert f"### Level {lower_level}:" in lower
            assert f"Level {lower_level}'s work" in lower
