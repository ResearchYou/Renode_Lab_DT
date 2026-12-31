"""What a failed check tells the participant: lamps by name, the times of the presses, early or late."""
import re

import corridor
import pytest


def reasons(level, mut, check, seed=1):
    failed, metrics = corridor.run_one((seed, level, mut, None))
    assert check in failed
    return " | ".join(metrics["_reasons"][check])


def test_a_phase_is_named_like_in_the_statement():
    text = reasons(1, "no_all_red", "phase-order")
    assert re.search(r"yellow was followed by (MAIN|CROSS) green, limit: all red next", text), text
    assert set(corridor.CLASS_WORDS) == {corridor.vehicle_class(m) for m in range(256)}


def test_the_pedestrian_message_has_the_presses_and_the_walks():
    text = reasons(1, "walk_without_request", "pedestrian")
    found = re.search(r"(\d+) walks for (\d+) presses, limit one walk per press; pressed at ([\d., ]+) s; "
                      r"walks began at ([\d., ]+)", text)
    assert found, text
    walks, presses = int(found[1]), int(found[2])
    assert walks > presses == len(found[3].split(", "))
    assert len(re.findall(r"\d+\.\d{3}", found[4])) == min(walks, 10)
    assert corridor.seconds_list([]) == "none"


@pytest.mark.parametrize("pos,cycle,words", [(7.2, 8000, "7.2 ms late"), (7992.5, 8000, "7.5 ms early")])
def test_a_start_off_the_grid_is_early_or_late(pos, cycle, words):
    assert corridor.off_grid(pos, cycle) == words


def test_the_grid_checks_say_the_side():
    assert re.search(r"MAIN green started \d+\.\d ms (early|late) for its offset in corridor time, limit 5 ms either way",
                     reasons(2, "drift_not_corrected", "corridor-offset"))
