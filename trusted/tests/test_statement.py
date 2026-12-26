"""The participant statement: rendered text, its rules and its glossary."""
from __future__ import annotations

import re
import subprocess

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
