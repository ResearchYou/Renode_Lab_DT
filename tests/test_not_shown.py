"""A check whose situation never came up: no pass, and beside a check that failed no failure either."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
import checks  # noqa: E402

yard = checks.judge.yard


def flown(policy, change=lambda plan: None):
    plan = yard.draw(2, 1)
    change(plan)
    return yard.fly(plan, policy), plan


def test_a_run_that_ends_early_reds_only_what_was_seen():
    """A cancel that is ignored keeps its route: no train moves, so no flicker and no release can be judged."""
    lines, plan = flown("cancel_ignored")
    rows, verdict, _ = checks.rows(lines, plan)
    ok = {row["id"]: row["ok"] for row in rows}
    assert verdict == "fail" and ok["cancel"] is False
    assert ok["debounce"] is None and ok["points"] is None
    assert not {"debounce", "points"} & yard.failed(lines, plan)
    assert "in this run no circuit flickered under a train" in [row["detail"] for row in rows]


def test_alone_a_missing_situation_fails():
    def no_flicker(plan):
        plan.plant_events[:] = [e for e in plan.plant_events if e.kind != "flicker"]

    lines, plan = flown("reference", no_flicker)
    assert yard.failed(lines, plan) == {"debounce"}
    assert checks.rows(lines, plan)[1] == "fail"


def test_a_flicker_over_an_empty_circuit_is_no_situation():
    """What the level 2 starter meets: the plan's fallback time flickers a circuit without a train."""
    lines, plan = flown("cancel_ignored")
    assert any(" FLICKER " in line for line in lines)
    assert isinstance(yard.evaluate(lines, plan)["debounce"], yard.NotShown)
