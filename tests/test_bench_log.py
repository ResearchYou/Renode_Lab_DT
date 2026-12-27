"""The bench's log and dumps of a flown run (tests/data: sw02-load3, seed 1, level 2, smoke
firmware with a 60 ms supervision) as the hub model's own parser and validator read them."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted/tools"))
import gen_plan  # noqa: E402

watch = gen_plan.model()
DATA = Path(__file__).resolve().parent / "data"


@pytest.fixture(scope="module")
def flown():
    lines = (DATA / "bench.log").read_text().splitlines()
    return lines, watch.dump_parse((DATA / "store.txt").read_text()), watch.draw(1, 2)


def test_every_line_is_time_and_kind(flown):
    lines, dumps, plan = flown
    events = watch.parse(lines)
    assert len(events) == len(lines)
    assert [e[1] for e in events].count("BOOT") == len(plan["lives"]) == len(dumps)
    assert lines[0].startswith("0 MODEL stackwatch 1 level=2 k=4 w_us=")
    assert lines[-1].split()[1:] == ["END", f"lives={len(plan['lives'])}"]


def test_the_models_validator_judges_it(flown):
    verdict = watch.evaluate(*flown)
    assert "void" not in verdict
    for check in ("record-written", "record-content", "safe-state", "supervision", "run-completes"):
        assert verdict[check] == "pass", verdict[check]
    # the smoke firmware keeps one slot, so the ring check must fail: the dumps are really read
    assert verdict["ring-sequence"].startswith("fail")


@pytest.mark.parametrize("keep", [0.5, 0.99])
def test_a_truncated_log_is_void(flown, keep):
    lines, dumps, plan = flown
    assert "void" in watch.evaluate(lines[: int(len(lines) * keep)], dumps, plan)


def test_a_missing_dump_is_void(flown):
    lines, dumps, plan = flown
    assert watch.evaluate(lines, dumps[:-1], plan) == {"void": "store dumps missing"}
