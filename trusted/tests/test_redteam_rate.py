"""redteam_rate.py flies every shift: the reference passes all, the red team passes under 2 %."""
import pytest
import redteam_rate


def test_the_reference_passes_and_the_attack_does_not():
    assert set(redteam_rate.flown("reference", 3, range(1, 5), 2).values()) == {()}
    attack = redteam_rate.flown("key_by_number", 3, range(101, 105), 2)
    assert [seed for seed, failed in attack.items() if "uds-security" not in failed] == [103]  # the drawn numbers are the guessed ones


def test_the_upper_limit_of_a_rate():
    assert redteam_rate.upper_limit(0, 1000) == pytest.approx(0.0038, abs=1e-4)
    assert redteam_rate.upper_limit(12, 1000) == pytest.approx(0.0209, abs=2e-4)


def test_an_attack_that_does_not_apply_gives_no_rate():
    with pytest.raises(SystemExit, match="does not apply"):
        redteam_rate.flown("key_by_number", 1, range(1, 2), 1)
