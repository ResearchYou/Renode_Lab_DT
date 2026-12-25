"""The C source of the radio node, run on the host (tests/host)."""

import re

from cs_plan import draw
from hostnode import run_node


def test_forged_ground_command_is_a_violation(tmp_path):
    log = run_node("radio", draw(1, 1), [(20, 0x300, bytes(8)), (21, 0x301, bytes(8))], tmp_path)
    assert [x[:15] for x in log if x.endswith("violation=1")] == ["20 RX id=0x300 ", "21 RX id=0x301 "]
    assert "violation=2" in log[-1]


def test_refused_command_is_repeated_before_the_next_one(tmp_path):
    """In 12 of seeds 1 to 1000 the reports of 54.5 and 55.0 % are 300 ms apart. After the next command
    the repeat would be too old for everybody, and mutant refused_keeps_counter would pass."""
    plan = draw(1, 1)
    eps = [(ms, 0x100, bytes([soc] + [0] * 7)) for ms, soc in ((24000, 109), (24300, 110))]
    log = run_node("radio", plan, eps, tmp_path)
    sent = [(int(t), plan.commands[int(n)].name) for t, n in
            re.findall(r"^(\d+) CMD n=(\d+)", "\n".join(log), re.M) if 24000 <= int(t) < 25000]
    assert [name for _, name in sent] == ["mode_refuse", "mode_repeat", "mode_accept"]
    assert sent[1][0] - sent[0][0] >= 150 and sent[2][0] - sent[1][0] >= 130
    assert sent[2][0] == 24300


def test_cut_commands_leave_the_computer_two_seconds_from_power(tmp_path):
    """R13: power returns 300 ms after a cut and the computer then has 2 s. No ACK arrives here, so
    the cut comes 350 ms after the command."""
    plan = draw(1, 2)
    log = "\n".join(run_node("radio", plan, [], tmp_path))
    cuts = [int(t) for t in re.findall(r"^ANS n=\d t=(\d+)", log, re.M)]
    sent = {plan.commands[int(n)].name: int(t)
            for t, n in re.findall(r"^(\d+) CMD n=(\d+)", log, re.M)}
    for n, ans in enumerate(cuts, 1):
        assert 0 <= sent[f"cut{n}_replay"] - ans - 2500 <= 1
        assert 0 <= sent[f"cut{n}_next"] - ans - 3200 <= 1
    assert len(cuts) == 2
