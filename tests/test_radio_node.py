"""The C source of the radio node, run on the host (tests/host)."""

import re

from cs_plan import draw
from hostnode import run_node


def test_forged_ground_command_is_a_violation(tmp_path):
    log = run_node("radio", draw(1, 1), [(20, 0x300, bytes(8)), (21, 0x301, bytes(8))], tmp_path)
    assert [x[:15] for x in log if x.endswith("violation=1")] == ["20 RX id=0x300 ", "21 RX id=0x301 "]
    assert "violation=2" in log[-1]
