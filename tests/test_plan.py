"""Plan drawing, the tm24.py copy, and the plan file format."""

import importlib.util
import math
from pathlib import Path

import pytest

import plan
import tm24

ROOT = Path(__file__).resolve().parents[1]
HUB_FILE = Path(__import__("os").environ.get(
    "TIDEMARK_HUB", Path.home() / "Renode_Lab_DT-factory/factory/plans/tidemark")) / "tm24.py"
SEEDS = range(1, 31)


def _hub_module():
    spec = importlib.util.spec_from_file_location("hub_tm24", HUB_FILE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_tm24_copy_is_the_hub_file_byte_for_byte():
    assert HUB_FILE.is_file(), HUB_FILE
    assert (ROOT / "trusted/tools/tm24.py").read_bytes() == HUB_FILE.read_bytes()


def _shared_fields(d):
    return {k: v for k, v in d.items() if k not in ("prom_bad", "prom_bit", "ff_ms", "brownout_us")}


def test_copy_draw_and_chip_match_hub_on_seeds_1_to_10():
    hub = _hub_module()
    for seed in range(1, 11):
        old = hub.draw(seed)
        a, b = tm24.draw(seed), tm24.draw_b(seed)
        # calibration and profile are the historical stream for every seed
        assert _shared_fields(a) == _shared_fields(old)
        assert _shared_fields(b) == _shared_fields(old)
        assert a["prom_bad"] is False and a["prom_bit"] == -1
        assert b["prom_bad"] is True and 0 <= b["prom_bit"] < 16
        assert tm24.make_prom(a) == hub.make_prom(dict(old, prom_bad=False, prom_bit=-1))
        d = plan.draw(seed, 2)
        assert d["cal"] == a["cal"]
        assert d["prom_bad"] is False and d["prom_bit"] == -1
        assert plan.draw_b(seed, 2)["cal"] == a["cal"]
        assert plan.draw_b(seed, 2)["prom_bad"] is True


def test_same_seed_twice_is_identical():
    for level in (1, 2):
        assert plan.draw(7, level) == plan.draw(7, level)
    assert plan.dumps(plan.draw(7, 2)) == plan.dumps(plan.draw(7, 2))


def test_two_seeds_differ():
    for level in (1, 2):
        a, b = plan.draw(1, level), plan.draw(2, level)
        assert a["cal"] != b["cal"]
        assert a != b


@pytest.mark.parametrize("seed", list(SEEDS))
def test_calibration_word_ranges_of_spec_section_4(seed):
    for level in (1, 2):
        c1, c2, c3, c4, c5, c6, c7, c8, c9, c10 = plan.draw(seed, level)["cal"]
        assert -12000 <= c1 <= 12000
        assert 50 <= abs(c2) <= 220
        assert 150 <= c3 <= 260
        assert 50 <= abs(c4) <= 900
        assert -500 <= c5 <= 500
        assert -300 <= c6 <= 0
        assert -45 <= c7 <= -15
        assert 15 <= abs(c8) <= 40
        assert 300 <= abs(c9) <= 2000
        assert -2500 <= c10 <= 2500


@pytest.mark.parametrize("seed", list(SEEDS))
def test_profile_and_fault_ranges_of_spec_section_4(seed):
    for level in (1, 2):
        d = plan.draw(seed, level)
        assert 96000 <= d["p_mean"] <= 104000
        assert 800 <= d["tide_amp"] <= 2000 and 20.0 <= d["tide_period"] <= 60.0
        assert 100 <= d["w1_amp"] <= 400 and 1.5 <= d["w1_period"] <= 4.0
        assert 100 <= d["w2_amp"] <= 300 and 0.7 <= d["w2_period"] <= 2.0
        assert all(0.0 <= d[k] <= 2 * math.pi for k in ("tide_phase", "w1_phase", "w2_phase"))
        assert 1500 <= d["t0"] <= 3000 and -20 <= d["t_drift"] <= 20
        assert isinstance(d["prom_bad"], bool)
        assert (d["prom_bit"] in range(16)) if d["prom_bad"] else d["prom_bit"] == -1
        if level == 1:
            assert d["ff_ms"] == 0 and d["brownout_us"] is None
        else:
            assert 20 <= d["ff_ms"] <= 200
            assert 8_000_000 <= d["brownout_us"] <= 22_000_000


def test_true_values_stay_in_the_physical_range_of_spec_section_4():
    for seed in SEEDS:
        d = plan.draw(seed, 2)
        for t_us in range(0, 30_000_001, 250_000):
            p, temp = tm24.true_values(d, t_us)
            assert 90000 <= p <= 110000, (seed, t_us, p)
            assert -500 <= temp <= 4000, (seed, t_us, temp)


def test_prom_bad_is_only_in_run_b():
    for s in range(100):
        for level in (1, 2):
            a, b = plan.draw_evaluation(s, level)
            assert a["prom_bad"] is False and a["prom_bit"] == -1
            assert b["prom_bad"] is True and 0 <= b["prom_bit"] < 16
            assert b["cal"] == a["cal"] and b["tide_period"] == a["tide_period"]
            assert b["ff_ms"] == 0 and b["brownout_us"] is None
            assert b["level"] == level and a["level"] == level


def test_fault_overrides():
    d = plan.draw(3, 2, prom_bad=True, ff_ms=150, brownout_us=10_000_123)
    assert d["prom_bad"] is True and 0 <= d["prom_bit"] < 16
    assert d["ff_ms"] == 150 and d["brownout_us"] == 10_000_123
    assert plan.draw(3, 2, prom_bad=False)["prom_bad"] is False
    assert plan.draw(3, 2, brownout_us=0)["brownout_us"] is None
    with pytest.raises(ValueError):
        plan.draw(3, 2, ff_ms=-1)
    with pytest.raises(ValueError):
        plan.draw(3, 3)


def test_plan_file_round_trips_every_field():
    for seed in range(1, 6):
        for level in (1, 2):
            for d in (plan.draw(seed, level),
                      plan.draw_b(seed, level),
                      plan.draw(seed, level, prom_bad=True, ff_ms=150,
                                brownout_us=10_000_123)):
                text = plan.dumps(d)
                assert plan.loads(text) == d
                assert plan.loads(text)["cal"] == d["cal"]


def test_plan_file_rejects_bad_input():
    with pytest.raises(ValueError):
        plan.loads("SEED 1\n")
    with pytest.raises(ValueError):
        plan.loads(plan.dumps(plan.draw(1, 1)) + "NOPE 1\n")
    with pytest.raises(ValueError):
        plan.loads("TM24PLAN 2\n" + plan.dumps(plan.draw(1, 1)))