"""Tests of the host model of RailLock."""
import itertools
import time

import pytest

import yard

SEEDS = tuple(range(1, 21))


# --- the route table: the whole 64-pair matrix worked by hand --------------------------------
# The sections each route owns (behind the signal, last included):
#   1 SW>M: T1, M      2 SW>L: T1, L      3 SE>M: T2, M      4 SE>L: T2, L
#   5 M>W:  T1, AW     6 L>W:  T1, AW     7 M>E:  T2, AE     8 L>E:  T2, AE
#
# Worked by hand, two pairs:
#   conflict(1, 4): route 1 owns {T1, M}, route 4 owns {T2, L}; the sets are disjoint, so
#                   1 and 4 do NOT conflict and may be set together.
#   conflict(1, 3): route 1 owns {T1, M}, route 3 owns {T2, M}; both own M, so 1 and 3
#                   conflict and never stand together.
# A route shares its own sections with itself, so conflict(n, n) is True.
# Row n, column m (m = 1..8): 1 conflict, 0 no conflict.
EXPECTED_MATRIX = {
    1: "11101100",
    2: "11011100",
    3: "10110011",
    4: "01110011",
    5: "11001100",
    6: "11001100",
    7: "00110011",
    8: "00110011",
}
NONCONFLICTING = [(1, 4), (1, 7), (1, 8), (2, 3), (2, 7), (2, 8), (3, 5), (3, 6),
                  (4, 5), (4, 6), (5, 7), (5, 8), (6, 7), (6, 8)]


def test_conflict_matrix_all_64_pairs():
    for a in range(1, 9):
        for b in range(1, 9):
            want = EXPECTED_MATRIX[a][b - 1] == "1"
            assert yard.conflict(a, b) is want, (a, b)
            assert yard.conflict(a, b) == yard.conflict(b, a)
    got = [(a, b) for a in range(1, 9) for b in range(a + 1, 9)
           if not yard.conflict(a, b)]
    assert got == NONCONFLICTING
    assert len(got) == 14
    conflicts = sum(1 for a in range(1, 9) for b in range(a + 1, 9)
                    if yard.conflict(a, b))
    assert conflicts == 14


def test_pure_functions_known_answers():
    assert yard.points_need(1, "P1") == 1 and yard.points_need(1, "P2") == 0
    assert yard.points_need(2, "P1") == 2 and yard.points_need(6, "P1") == 2
    assert yard.points_need(3, "P2") == 1 and yard.points_need(8, "P2") == 2
    assert yard.admits(1, {"T1": True, "M": True}) is True
    assert yard.admits(1, {"T1": True, "M": False}) is False
    assert yard.admits(5, {"T1": True, "AW": True, "M": False}) is True
    free = {s: True for s in yard.SECTIONS}
    det_p1n = {"P1": (1, 0), "P2": (1, 0)}
    det_p1r = {"P1": (0, 1), "P2": (1, 0)}
    assert yard.aspect(1, det_p1n, free) == 1
    assert yard.aspect(2, det_p1n, free) == 0
    assert yard.aspect(2, det_p1r, free) == 1
    det_p2r = {"P1": (1, 0), "P2": (0, 1)}
    assert yard.aspect(7, det_p2r, free) == 0
    assert yard.aspect(4, det_p2r, free) == 1
    assert yard.aspect(1, det_p1n, dict(free, M=False)) == 0
    assert yard.aspect(0, det_p1n, free) == 0


def test_the_route_table_keeps_two_trains_apart_up_to_four_grants():
    result = yard.enumerate_table(4)
    assert result["states"] > 500 and result["grants"] > 500
    assert result["accidents"] == []


# --- rows ------------------------------------------------------------------------------------
# (checks that fail on every seed, checks that fail on some seeds); every other check passes.
ROWS = {
    1: {
        "no_point_stop": ("points", ""),
        "wrong_point_direction": ("answers grant lock points release run-completes safety", ""),
        "green_before_detection": ("aspect safety", "answers grant lock release"),
        "green_at_fixed_time": ("aspect safety", "answers grant lock release"),
        "green_stays_on": ("aspect", ""),
        "no_route_lock": ("answers lock release safety", ""),
        "ignores_occupied": ("answers grant lock points safety", ""),
        "no_point_timeout": ("answers grant", ""),
        "timeout_keeps_route": ("answers grant safety", ""),
        "drives_under_train": ("release safety", "points"),
        "section_release_l1": ("answers grant lock points safety", ""),
        "release_never": ("answers grant points release safety", ""),
        "release_by_timer": ("answers aspect lock release safety", "grant points"),
        "green_on_occupied": ("aspect", ""),
        "always_refused": ("answers aspect grant points release run-completes safety", ""),
        "accept_stay_red": ("answers aspect grant points release run-completes safety", ""),
        "always_green": ("aspect grant release safety", ""),
        "constant_example_table": ("answers aspect grant points release safety",
                                   "lock run-completes"),
        "no_failed_answer": ("answers", ""),
    },
    2: {
        "no_point_stop": ("points", ""),
        "wrong_point_direction": ("answers grant lock points release safety", ""),
        "green_before_detection": ("aspect", "answers cancel debounce grant lock safety"),
        "green_at_fixed_time": ("answers aspect cancel grant lock", "safety"),
        "green_stays_on": ("aspect lock", ""),
        "no_route_lock": ("answers grant lock points safety", ""),
        "ignores_occupied": ("answers cancel grant lock points safety", "release"),
        "no_point_timeout": ("answers grant", ""),
        "timeout_keeps_route": ("answers grant release safety", ""),
        "drives_under_train": ("debounce points safety", ""),
        "release_never": ("answers grant lock release safety", ""),
        "release_by_timer": ("answers aspect cancel grant lock release",
                             "debounce points safety"),
        "green_on_occupied": ("aspect lock", ""),
        "release_whole_l2": ("answers grant points safety", ""),
        "release_unoccupied": ("answers aspect cancel grant lock points release "
                               "run-completes safety", ""),
        "no_debounce": ("debounce", ""),
        "cancel_ignored": ("answers aspect cancel grant lock points safety", ""),
        "cancel_immediate": ("answers cancel lock", ""),
        "cancel_keeps": ("answers cancel grant lock points safety", ""),
        "cancel_no_red": ("aspect cancel grant", "release"),
        "green_on_point_loss": ("aspect", ""),
        "redrive_on_point_loss": ("points", ""),
        "always_refused": ("answers aspect cancel grant points release run-completes safety", ""),
        "accept_stay_red": ("answers aspect grant points release run-completes safety", ""),
        "always_green": ("aspect cancel debounce grant release safety", ""),
        "constant_example_table": ("answers aspect cancel grant points release safety",
                                   "lock run-completes"),
        "no_failed_answer": ("answers", ""),
    },
}
CASES = [(level, name) for level in ROWS for name in ROWS[level]]


def test_rows_cover_every_mutant_and_red_team():
    for level in (1, 2):
        assert set(ROWS[level]) == set(yard.MUTANTS[level]) | set(yard.RED_TEAM[level])
        assert all(always for always, _ in ROWS[level].values())
    assert len(yard.MUTANTS[1]) >= 12 and len(yard.MUTANTS[2]) >= 14
    assert len(yard.ALTERNATIVES[1]) >= 3 and len(yard.ALTERNATIVES[2]) >= 3


@pytest.mark.parametrize("level,name", CASES)
def test_row_fails_its_checks(level, name):
    always, sometimes = (frozenset(x.split()) for x in ROWS[level][name])
    assert always
    for seed in SEEDS:
        plan = yard.draw(level, seed)
        got = yard.failed(yard.fly(plan, name), plan)
        assert got, (seed, name)
        assert always <= got <= always | sometimes, (seed, name, got)


# --- accepted alternatives, the ends of the ranges, and two ends together ---------------------
@pytest.mark.parametrize("level", (1, 2))
def test_reference_and_alternatives_pass(level):
    for seed in SEEDS:
        plan = yard.draw(level, seed)
        for name in ["reference"] + list(yard.ALTERNATIVES[level]):
            assert not yard.failed(yard.fly(plan, name), plan), (seed, name)


def test_range_ends_and_two_ends_together_pass():
    # scan 5 ms and 20 ms, points one after the other or both at once, a level 1 design that
    # waits up to the stated time before green, a level 2 design that debounces both edges:
    # each end alone and the ends together (R-a).
    for level in (1, 2):
        for seed in SEEDS:
            plan = yard.draw(level, seed)
            for scan, serial, wait, both in itertools.product(
                    (5, 20), (False, True), (False, True), (False, True)):
                if level == 1 and both:
                    continue
                if level == 2 and wait:
                    continue
                pol = yard.Policy(scan_ms=scan, drive_serial=serial, wait_green=wait,
                                  debounce_occ_us=yard.DEBOUNCE_OCC_US if both else 0)
                got = yard.failed(yard.fly(plan, pol), plan)
                assert not got, (level, scan, serial, wait, both, seed, got)


@pytest.mark.parametrize("level", (1, 2))
def test_do_nothing_fails_every_check_but_completion(level):
    for seed in SEEDS:
        plan = yard.draw(level, seed)
        got = yard.failed(yard.fly(plan, "silent"), plan)
        assert got == frozenset(yard.CHECKS[level]) - {"run-completes"}, seed


def test_no_accident_with_the_reference():
    for level in (1, 2):
        for seed in SEEDS:
            plan = yard.draw(level, seed)
            lines = yard.fly(plan, "reference")
            assert not any(" ACCIDENT " in f" {ln} " for ln in lines), (level, seed)
            assert not yard.failed(lines, plan), (level, seed)


# --- the validator ---------------------------------------------------------------------------
@pytest.mark.parametrize("level,drops", (
    (1, ("MODEL", "END", "STAMP", "REQ")),
    (2, ("MODEL", "END", "STAMP", "REQ", "PDROP", "FLICKER", "PFAULT")),
))
def test_a_log_without_the_models_lines_is_void(level, drops):
    plan = yard.draw(level, 1)
    lines = yard.fly(plan, "reference")
    for drop in drops:
        k = next(i for i, s in enumerate(lines) if len(s.split()) > 1
                 and s.split()[1] == drop)
        with pytest.raises(yard.Void):
            yard.evaluate(lines[:k] + lines[k + 1:], plan)


def test_an_answer_the_firmware_owes_is_a_failure_not_void():
    plan = yard.draw(1, 1)
    lines = yard.fly(plan, "reference")
    k = next(i for i, s in enumerate(lines) if len(s.split()) > 1
             and s.split()[1] == "ANS")
    got = yard.failed(lines[:k] + lines[k + 1:], plan)
    assert "answers" in got


def test_a_headless_log_is_void():
    plan = yard.draw(1, 1)
    with pytest.raises(yard.Void):
        yard.evaluate([], plan)


def test_rg_gap_and_every_situation_arise():
    for level in (1, 2):
        for seed in SEEDS:
            plan = yard.draw(level, seed)
            for name in ["reference"] + list(yard.ALTERNATIVES[level]):
                lines = yard.fly(plan, name)
                rg = yard.rg_counts(lines, plan)
                assert rg["close"] == [], (level, seed, name, rg["close"])
                if rg["min_gap_us"] is not None:
                    assert rg["min_gap_us"] >= yard.REACT_US, (level, seed, name)
                sit = yard.situations(lines, plan)
                assert all(v > 0 for v in sit.values()), (level, seed, name, sit)

def test_rg_cancel_without_approach_has_no_8s_lock():
    # seeds 134 and 800 cancelled route 5 with nobody in AW; the route was given back
    # at once and the 8 s lock does not follow, so the next request is not 0.8 s after it.
    for seed in (134, 800):
        plan = yard.draw(2, seed)
        lines = yard.fly(plan, "reference")
        rg = yard.rg_counts(lines, plan)
        assert rg["close"] == [], (seed, rg["close"])
        assert rg["min_gap_us"] >= yard.REACT_US, (seed, rg["min_gap_us"])
