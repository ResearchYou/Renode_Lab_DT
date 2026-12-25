"""R12 compares with a copy of budget.best: it must give what the original gives."""

import budget
import cs_best
from cs_plan import draw_energy


def test_best_payload_time_is_that_of_budget_py():
    for seed in range(1, 21):
        assert cs_best.best(draw_energy(seed)) == budget.best(budget.draw(seed)), seed
