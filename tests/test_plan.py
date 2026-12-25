"""The stimulus over many draws: what the statement promises and what the checks rely on."""

from collections import Counter

import pytest
from vault_plan import CYCLES, GRID, MS, Plan

PLANS = [Plan(seed) for seed in range(1, 1001)]


def test_a_draw_is_reproducible_and_seeds_differ():
    assert Plan(5).text() == Plan(5).text() != Plan(6).text()


def test_right_means_the_pin_of_that_slot():
    for plan in PLANS:
        assert 3 <= len(plan.pins) <= 6 and len(set(plan.pins.values())) == len(plan.pins)
        for e in plan.entries:
            assert e.right == (plan.pins.get(e.slot) == e.digits)
            assert e.t % (10 * MS) == 0


def test_analyser_entries_have_the_stated_number_of_right_digits():
    for plan in PLANS:
        rows = [e for e in plan.entries if e.cycle >= 0]
        assert len(rows) == 4 * CYCLES
        for e in rows:
            same = [i for i in range(6) if e.digits[i] == plan.pins[e.slot][i]]
            assert same == ([i for i in range(6) if i != e.wrong_at] if e.wrong_at >= 0 else [])
        groups = Counter((max(e.wrong_at for e in rows if e.cycle == c), next(e.role for e in rows if e.cycle == c)) for c in range(CYCLES))
        assert len(groups) == 12 and set(groups.values()) == {3}


def test_no_accidental_lockout_and_no_counting_pattern():
    """Only the last three phases reach five; where right entries fall among the wrong ones is drawn."""
    patterns = set()
    for plan in PLANS:
        run = 0
        for e in plan.entries:
            if e.phase in ("visits", "analyser"):
                run = 0 if e.right else run + 1
                assert run <= 4
        patterns.add("".join("R" if e.right else "w" for e in plan.entries if e.phase == "analyser"))
    assert len(patterns) == len(PLANS)


def test_nearest_rejected_values_are_offered():
    for plan in PLANS:
        visits = [e for e in plan.entries if e.phase == "visits"]
        slips = [e for e in visits if not e.right]
        differ = [[i for i in range(6) if e.digits[i] != plan.pins[e.slot][i]] for e in slips if e.slot in plan.pins]
        assert [0] in differ and [5] in differ
        assert any(e.slot not in plan.pins for e in slips) and any(e.digits in plan.pins.values() for e in slips)
        assert any(sorted(e.digits) == sorted(plan.pins.get(e.slot, "")) for e in slips)
        times = [e.t for e in plan.entries if e.phase == "lock-out"]
        assert 29700 * MS in {b - a for a in times for b in times} and 30500 * MS in {b - a for a in times for b in times}


def test_entries_leave_room_for_the_answer_and_the_boot():
    for plan in PLANS:
        starts = [t for _, t in plan.phases]
        for a, b in zip(plan.entries, plan.entries[1:]):
            # 0.9 s is the longest a cut waits for an answer, 0.5 s what a boot may take.
            assert b.t - a.t >= (GRID if a.cut == "-" else 1400 * MS) or a.phase == "battery" and b.role == "inside" and b.t - a.t == 1000 * MS
            assert not any(a.t < s < a.t + GRID for s in starts)
        assert plan.end <= 240_000 * MS


@pytest.mark.parametrize("seed", [1, 77])
def test_script_text(seed):
    lines = Plan(seed).text().splitlines()
    times = [int(line.split()[0]) for line in lines if line[0].isdigit()]
    assert times == sorted(times) and lines[-1].endswith(" end") and lines[0] == "store 1 4096"
