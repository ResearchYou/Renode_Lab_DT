"""The model's level 1 node sleeps in a slow read, as the level 1 solution does on the twin."""
import pytest

import bus


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_its_data_comes_after_the_read_and_without_the_token(seed):
    plan = bus.draw(2, seed)
    log = bus.Sim(plan, bus.Node(1)).run()
    result, _, _ = bus.evaluate(log, plan)
    assert result["turn"] and result["ignores"]
    asked = next(int(x.split()[0]) for x in log if " EV req " in x and int(x.split()[4]) >= 0x80)
    read = next(int(x.split()[0]) for x in log if " READ " in x and int(x.split()[2]) >= 0x80)
    assert read - asked >= bus.SLOW_READ
