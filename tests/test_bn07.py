"""bn07: the slow point moved into level 1.  Goal check (c): level 2's verdicts on its old plan
(plans and runs of the model at 6e0d9d3b in tests/data/bn07-level2-before.json) are unchanged for
every [level 2] EXPECTED row at seeds 1 and 2.  Also each Q3 wrong row and Q4 accepted alternative
at seeds 1 and 2."""
import json
from pathlib import Path

import pytest

import bus

ROOT = Path(__file__).resolve().parents[1]
BEFORE = json.loads((ROOT / "tests/data/bn07-level2-before.json").read_text())
MOVED = {"deferred_never", "deferred_without_token", "one_deferred_slot", "slow_without_postponed"}
NEW_L1_MUTANTS = {"slow_in_bus_thread", "deferred_reuses_first", "deferred_plus_report"}
Q3 = ("slow_in_bus_thread", "slow_without_postponed", "deferred_never",
      "deferred_without_token", "stale_value", "one_deferred_slot",
      "deferred_reuses_first", "two_frames", "deferred_plus_report")
Q4 = ("single_reader", "reader_per_request", "postpones_all")


def test_level_2_old_plan_verdicts_are_unchanged():
    compared = differing = 0
    staying = moved = 0
    for label, row in BEFORE["rows"].items():
        for seed in ("1", "2"):
            old_plan = BEFORE["plans"][seed]
            result, _, verdict = bus.evaluate(bus.fly(2, old_plan, label), old_plan)
            got = [verdict, sorted(c for c, w in result.items() if w)]
            compared += 1
            if label in MOVED:
                moved += 1
            else:
                staying += 1
            if label == "never_sleeps":
                # tk09: the model now stops the spin row at the busy limit's first mark (2.601 s)
                # instead of the old processor-budget cut (3.97 s); both fail run-completes (seed 2
                # now also sees retry inside the shorter log).
                assert verdict == row[seed][0] == "fail" and "run-completes" in got[1] and "run-completes" in row[seed][1]
                continue
            differing += got != row[seed]
    assert compared == 82 and differing == 0
    assert staying == 74 and moved == 8
    for seed in ("1", "2"):
        assert bus.draw(2, int(seed)) == BEFORE["plans"][seed]


def test_the_moved_and_new_rows_are_in_the_level_1_model_lists():
    assert MOVED <= set(bus.MUTANTS1)
    assert not (MOVED & set(bus.MUTANTS2))
    assert NEW_L1_MUTANTS <= set(bus.MUTANTS1)
    assert set(Q4) <= set(bus.ALTS1)
    assert "postponed" in bus.CHECKS1 and "deferred" in bus.CHECKS1


EXISTING = {"token", "poll-answer", "turn", "one-frame", "outbox"}


@pytest.mark.parametrize("name", Q3)
def test_each_q3_row_fails_at_seeds_1_and_2(name):
    assert name in bus.MUTANTS1
    failed = []
    for seed in (1, 2):
        plan = bus.draw(1, seed)
        result, _, verdict = bus.evaluate(bus.fly(1, plan, name), plan)
        assert verdict == "fail", (name, seed, result)
        failed.append({c for c, w in result.items() if w})
    assert failed[0] and failed[1]
    # the old level 1 checks that catch some of these are named in the study; the row is caught
    # by a run check at both seeds (host-tests is red only for codec patches, not these)


@pytest.mark.parametrize("name", Q4)
def test_each_q4_alternative_passes_at_seeds_1_and_2(name):
    assert name in bus.ALTS1
    for seed in (1, 2):
        plan = bus.draw(1, seed)
        result, _, verdict = bus.evaluate(bus.fly(1, plan, name), plan)
        assert verdict == "pass", (name, seed, {c: w for c, w in result.items() if w})
