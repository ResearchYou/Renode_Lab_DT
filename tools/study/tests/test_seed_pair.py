import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import seed_pair  # noqa: E402


def test_dotnet_random_matches_plant_fault_kinds():
    assert seed_pair.fault_kind(17) == "stuck"
    assert seed_pair.fault_kind(301) == "stuck"
    assert seed_pair.fault_kind(302) == "missing"
    assert seed_pair.fault_kind(104) == "stuck"
    assert seed_pair.fault_kind(105) == "stuck"


def test_second_seed_has_the_other_fault_kind():
    for seed in (17, 101, 104, 301, 306, 1234):
        second = seed_pair.second_seed(seed)
        assert second > seed
        assert seed_pair.fault_kind(second) != seed_pair.fault_kind(seed)
        if seed != 17 and seed != 104 and seed != 306:
            assert second == seed + 1
    assert seed_pair.second_seed(17) == 19
    assert seed_pair.second_seed(104) == 106
    assert seed_pair.second_seed(306) == 308


def test_large_seeds_follow_the_32_bit_arithmetic_of_dotnet():
    """Above 161803398 the .NET generator starts from a negative entry.  The values are those
    of System.Random; the C# plant and trusted/hostfly flew the same noise with these seeds."""
    for seed, first in ((302, 0.49868815508610015), (1999999999, 0.5820837857118266)):
        assert abs(seed_pair.DotNetRandom(seed).next_double() - first) < 1e-15


def test_third_seed_is_one_after_the_second():
    for seed in (1, 17, 301, 1234):
        assert seed_pair.third_seed(seed) == seed_pair.second_seed(seed) + 1
        assert seed_pair.third_seed(seed) != seed_pair.second_seed(seed)
