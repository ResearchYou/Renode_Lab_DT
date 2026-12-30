"""The trigger the end of the run cuts off: no driver is asked for a raw read that was still to come."""
from __future__ import annotations

import pytest

import checks
import flight
import logparse


@pytest.fixture(scope="module")
def log(tmp_path_factory):
    out = tmp_path_factory.mktemp("pipelined")
    flight.run_variant("accepted_pipelined", 1, 1, out, quiet=True)
    return (out / "a" / "tm24.log").read_text(encoding="utf-8").splitlines()


def _status(lines):
    parsed = logparse.parse("\n".join(lines))
    return {c(parsed, [], {}, 1).status
            for c in (checks.check_busy_read, checks.check_raw_one_frame)}


def _last(lines, kind):
    return max(i for i, line in enumerate(lines) if line.split()[1] == kind)


def _cut(lines, after_us):
    """The same run, ended `after_us` after its last trigger."""
    end = int(lines[_last(lines, "BUSY_START")].split()[0]) + after_us
    return [line for line in lines if int(line.split()[0]) < end and line.split()[1] != "END"] + [
        f"{end} END"]


def test_the_run_ends_with_an_unread_trigger(log):
    last = _last(log, "BUSY_START")
    assert not [line for line in log[last:] if line.split()[1] == "LATCH"]
    assert _status(log) == {"pass"}


@pytest.mark.parametrize("after_us", [2000, 50000, 105000])
def test_a_trigger_at_most_one_period_old_is_not_judged(log, after_us):
    assert _status(_cut(log, after_us)) == {"pass"}


def test_an_older_unread_trigger_fails(log):
    assert _status(_cut(log, 105001)) == {"fail"}


def test_an_unread_trigger_inside_the_run_fails(log):
    """The frames of one raw read taken out of the middle of the run."""
    middle = [i for i, line in enumerate(log) if line.split()[1] == "LATCH"][40]
    first = max(i for i in range(middle) if log[i].split()[1:3] == ["CS_EDGE", "0"])
    last = min(i for i in range(middle, len(log)) if log[i].split()[1:3] == ["CS_EDGE", "1"])
    assert _status(log[:first] + log[last + 1:]) == {"fail"}
