"""The figures quoted in SPEC.md section 3 follow from pin_numbers.py."""
import re
from pathlib import Path

import pin_numbers as n

SPEC = (Path(__file__).parent / "SPEC.md").read_text()


def base(pos, g, i):
    """Duration that varies with the position in the cycle and grows with the log."""
    return 900 + 40 * (pos == 3) + 11 * i


def test_guessing_probability():
    assert n.guesses(n.SHIFT_S) == 965 and "965 guesses" in SPEC
    assert n.guesses(n.SHIFT_S) / n.PINS < 1e-3 < n.guesses(n.SHIFT_S, lock=20) / n.PINS


def test_interrupted_cycles():
    assert 1.2e-4 < n.tail(15, 8, 0.12) < 1.4e-4


def test_statistic_cancels_position_and_drift_and_sees_one_instruction():
    assert n.quad_statistic(base, p_isr=0.03, draws=500) == (0, 0)
    low, high = n.quad_statistic(lambda p, g, i: base(p, g, i) + g, p_isr=0.03, draws=500)
    assert low >= 1.0 and high <= 5


def test_mutant_and_check_names_in_the_spec():
    checks = set(re.findall(r"^\| `([a-z-]+)` \| [12] \|", SPEC, re.M))
    assert len(checks) == 12
    section = SPEC.split("## 6. Mutants")[1].split("## 7.")[0]
    named = set(re.findall(r"`([a-z]+(?:-[a-z]+)+)`", section))
    assert named and named <= checks
    assert max(int(i) for i in re.findall(r"(?:^\| |[;:] )(\d+) (?:\| )?`", section, re.M)) >= 34
