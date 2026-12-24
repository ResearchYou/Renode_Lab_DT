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
