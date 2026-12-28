"""The slow point at level 1 (bn07): the new level 1 reference postpones and defers; the old
blocking-read node is kept as the `slow_in_bus_thread` mistake; the new level 1 solution is
level 2's starter and passes level 1's checks on a level 2 plan."""
import pytest

import bus


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_slow_in_bus_thread_holds_the_bus_and_sends_late(seed):
    plan = bus.draw(2, seed)
    log = bus.Sim(plan, bus.Node(1, ("slow_in_bus_thread",))).run()
    result, _, _ = bus.evaluate(log, plan)
    assert result["turn"] and result["ignores"] and result["postponed"]
    asked = next(int(x.split()[0]) for x in log if " EV req " in x and int(x.split()[4]) >= 0x80)
    read = next(int(x.split()[0]) for x in log if " READ " in x and int(x.split()[2]) >= 0x80)
    assert read - asked >= bus.SLOW_READ


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_new_level_1_passes_its_checks_on_its_own_plan(seed):
    plan = bus.draw(1, seed)
    result, _, verdict = bus.evaluate(bus.fly(1, plan, "reference"), plan)
    assert verdict == "pass" and not any(result.values())


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_new_level_1_solution_on_a_level_2_plan_fails_only_level_2_checks(seed):
    plan = bus.draw(2, seed)
    log = bus.Sim(plan, bus.Node(1)).run()
    result, _, verdict = bus.evaluate(log, plan)
    assert verdict == "fail"
    assert {c for c, w in result.items() if w} == {
        "lost-token", "retry", "search", "new-master", "poll-rate", "sole"}