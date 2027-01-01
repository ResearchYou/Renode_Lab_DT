"""The plan text holds what yard.draw drew and the draw words the model takes its times from."""
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
import gen_plan  # noqa: E402
from gen_plan import yard  # noqa: E402

CASES = [(level, seed) for level in (1, 2) for seed in (1, 2, 3)]


@pytest.mark.parametrize("level,seed", CASES)
def test_plan_text_is_the_draw(level, seed):
    plan = yard.draw(level, seed)
    assert gen_plan.parse(gen_plan.text(plan)) == plan


def model_randrange(words, start, stop, step):
    """InterlockingPlant.RandRange: words is an iterator of raw 32-bit words."""
    n = (stop - start + step - 1) // step
    while True:
        r = next(words) >> (32 - n.bit_length())
        if r < n:
            return start + step * r


@pytest.mark.parametrize("level,seed", CASES)
def test_draw_words_give_the_host_models_times(level, seed):
    host = random.Random(seed * 7919 + level)
    words = iter(gen_plan.words(seed, level))
    ranges = ((yard.POINT_MIN_US, yard.POINT_MAX_US + 1, 10_000),
              (1_000_000, 2_000_001, 100_000))
    order = random.Random(0)
    for _ in range(60):
        bounds = ranges[order.randrange(2)]
        assert model_randrange(words, *bounds) == host.randrange(*bounds)


def test_cut_plan_is_refused():
    text = gen_plan.text(yard.draw(1, 1))
    with pytest.raises(ValueError):
        gen_plan.parse(text[:-5])


def test_the_host_model_used_is_the_trees_own_copy():
    assert Path(yard.__file__).resolve() == ROOT / "trusted" / "model" / "yard.py"


@pytest.mark.parametrize("level", [1, 2])
def test_the_drawn_fault_begins_before_its_request(level):
    """Also for a design that reads the inputs first and the desk last in one look."""
    for seed in range(1, 11):
        plan = yard.draw(level, seed)
        step = next(i for i, st in enumerate(plan.steps) if st.point_fault)
        lines = [line.split() for line in yard.fly(plan, "answer_last")]
        request = next(int(w[0]) for w in lines if w[1] == "REQ" and f"i={step}" in w)
        fault = [int(w[0]) for w in lines if w[1] == "PFAULT"]
        assert fault == [request - 20_000, request + 6_500_000]
