"""judge.py: the plan file says what the draw says, and a cut log is void."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted/tools"))
import gen_plan  # noqa: E402
import judge  # noqa: E402

meter = gen_plan.meter


@pytest.mark.parametrize("seed,level", [(1, 1), (1, 2), (7, 2)])
def test_plan_file_judges_like_the_draw(seed, level):
    plan = meter.draw(seed, level)
    lines = meter.simulate(plan, meter.reference(level))
    again = judge.plan_from_text(gen_plan.drawn(seed, level))
    assert again.new_period_ms == plan.new_period_ms
    verdicts, m = judge.judge(lines, again)
    assert verdicts == meter.evaluate(lines, plan)[0]
    assert {r for r, _ in verdicts.values()} == {"pass"}, verdicts


@pytest.mark.parametrize("cut", ["half", "no_end", "mid_line", "empty"])
def test_a_cut_log_is_void(cut):
    plan = meter.draw(1, 1)
    lines = meter.simulate(plan, meter.reference(1))
    lines = {"half": lines[: len(lines) // 2], "no_end": lines[:-1],
             "mid_line": lines[:-2] + [lines[-2][:9]], "empty": []}[cut]
    verdicts, _ = judge.judge(lines, plan)
    assert {r for r, _ in verdicts.values()} == {"void"}
