"""The line count of line-period: 75 of the 100 lines of a level 1 run (SPEC section 5's note)."""
from __future__ import annotations

import pytest

import checks
import margins
import table


class _Line:
    def __init__(self, n: int):
        self.line_no, self.t_us, self.text = n, n * 100000, f"T={n * 100} P=1 C=1"


@pytest.mark.parametrize("count,status", [(100, "pass"), (75, "pass"), (74, "fail")])
def test_line_period_needs_75_lines(monkeypatch, count, status):
    monkeypatch.setattr(checks, "_data_lines", lambda uart: [(_Line(n), n, 1, 1) for n in range(count)])
    found = checks.check_line_period(None, [], {}, 1)
    assert found.status == status, found.detail


def test_report_text_and_margins_say_the_same_count():
    need = int(round(checks.LINE_COUNT_FRACTION * checks.L1_EXPECTED_LINES))
    assert need == 75
    assert f"at least {need} data lines" in table.BY_ID["line-period"].expected
    assert [r[3] for r in margins.ROWS if r[1] == "data lines in 10 s"] == [need]
