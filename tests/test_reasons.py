"""Every reason the validator gives names a time of the run, unless nothing happened at all."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted" / "model"))

import yard  # noqa: E402

NOTHING = re.compile(r"no (green signal|point drive) was ever (shown|commanded)$|in this run no .*$")


@pytest.mark.parametrize("level", (1, 2))
def test_every_reason_names_a_time(level):
    plan = yard.draw(level, 1)
    seen = 0
    for name, policy in yard.policies(level).items():
        for check, text in yard.evaluate(yard.fly(plan, policy), plan).items():
            if text is None:
                continue
            seen += 1
            assert re.search(r"\d+\.\d{6} s", text) or NOTHING.match(text), (name, check, text)
    assert seen > 60


def test_a_lock_that_ended_at_once_is_told_as_a_release():
    plan = yard.draw(2, 1)
    why = yard.evaluate(yard.fly(plan, "cancel_immediate"), plan)["cancel"]
    assert "was released at" in why and "0 us later, lock 8000000" in why
