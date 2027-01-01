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


# --- E1 and E2: the board and the panel -----------------------------------------------------
class _BareBoard:
    """Only the eight things E1 allows; no plan, plant or sim anywhere."""
    def __init__(self):
        self.now = 0
        self.request = None
        self.tc_val = {s: 1 for s in yard.SECTIONS}

    def tc(self, sec):
        return self.tc_val[sec]

    def det(self, point):
        return (1, 0) if point == "P1" else (1, 0)

    def drive(self, point, on, direction=None):
        pass

    def green(self, signal, on):
        pass

    def answer(self, number, st):
        pass

    def locks(self, mask):
        pass


def test_fw_sees_only_the_board():
    board = _BareBoard()
    fw = yard.Fw(board, 2, yard.Policy())
    fw.step()
    full = yard.Sim(yard.draw(2, 1), yard.Policy())
    fw2 = full.fw
    names = ("sim", "plant", "plan")
    for obj in (fw, fw2, fw2.board):
        for a in names:
            assert not hasattr(obj, a), (type(obj), a)
        d = getattr(obj, "__dict__", {})
        for k, v in d.items():
            assert not isinstance(v, (yard.Sim, yard.Plant, yard.Plan)), (k, type(v))
        for k in dir(obj):
            v = getattr(obj, k, None)
            assert not isinstance(v, (yard.Sim, yard.Plant, yard.Plan)), (k, type(v))
    # the real Fw works on the bare board as well
    board2 = _BareBoard()
    fw3 = yard.Fw(board2, 2, yard.Policy())
    board2.request = {"n": 1, "op": "set", "route": 7}
    fw3.step()


def test_the_panel_is_logged_and_release_is_gone():
    for level in (1, 2):
        plan = yard.draw(level, 1)
        lines = yard.fly(plan, "reference")
        assert any(" LOCKS mask=" in ln for ln in lines)
        assert not any(" RELEASE " in ln for ln in lines)
        # panel bits are set while a route holds the section and cleared at release
        masks = [int(ln.split("mask=")[1]) for ln in lines if " LOCKS mask=" in ln]
        assert masks[0] == 0 and max(masks) != 0 and masks[-1] == 0 or level == 2


def test_trains_have_front_entry_and_rear_exit_logged():
    plan = yard.draw(2, 1)
    lines = yard.fly(plan, "reference")
    enters = [ln for ln in lines if " TRAIN " in ln and "action=enter" in ln]
    leaves = [ln for ln in lines if " TRAIN " in ln and "action=leave" in ln]
    assert enters and leaves
    # a train occupies two sections at once while its length crosses the boundary
    by_tid = {}
    for ln in lines:
        if " TRAIN " not in ln:
            continue
        f = yard._fields(ln.split()[2:])
        if f.get("action") == "enter":
            by_tid.setdefault(f["id"], []).append(int(ln.split()[0]))
    assert any(len(v) >= 2 for v in by_tid.values())


# --- rows ------------------------------------------------------------------------------------
# (checks that fail on every seed, checks that fail on some seeds); every other check passes.
ROWS = {
    1: {
        "no_point_stop": ("points", ""),
        "wrong_point_direction": ("points run-completes safety", ""),
        "green_before_detection": ("answers aspect release safety", ""),
        "green_at_fixed_time": ("aspect", "answers grant release safety"),
        "green_stays_on": ("aspect", ""),
        "no_route_lock": ("answers lock safety", ""),
        "ignores_occupied": ("answers aspect grant lock safety", "run-completes"),
        "no_point_timeout": ("answers", ""),
        "timeout_keeps_route": ("answers grant release safety", ""),
        "drives_under_train": ("points release safety", ""),
        "section_release_l1": ("release", ""),
        "release_never": ("answers grant release safety", "run-completes"),
        "release_by_timer": ("answers aspect grant lock release", "run-completes safety"),
        "green_on_occupied": ("aspect", ""),
        "always_refused": ("answers aspect grant points release run-completes safety", ""),
        "accept_stay_red": ("aspect grant release run-completes safety", ""),
        "always_green": ("aspect grant release safety", "answers points"),
        "constant_example_table": ("answers aspect grant points release run-completes safety", "lock"),
        "no_failed_answer": ("answers grant lock release", ""),
        "panel_right_answers_wrong": ("answers grant lock points safety", ""),
    },
    2: {
        "no_point_stop": ("answers grant points run-completes safety", "cancel"),
        "wrong_point_direction": ("answers aspect cancel grant points run-completes safety", ""),
        "green_before_detection": ("answers aspect cancel grant points run-completes safety", ""),
        "green_at_fixed_time": ("answers aspect cancel grant points run-completes safety", ""),
        "green_stays_on": ("aspect lock", ""),
        "green_on_occupied": ("aspect lock", ""),
        "no_route_lock": ("answers debounce grant lock points safety", ""),
        "ignores_occupied": ("answers aspect cancel grant lock points release "
                             "run-completes safety", ""),
        "no_point_timeout": ("answers", ""),
        "timeout_keeps_route": ("answers cancel grant release", ""),
        "drives_under_train": ("points safety", ""),
        "release_never": ("answers cancel lock release safety", ""),
        "release_by_timer": ("answers grant lock release safety",
                             "aspect cancel debounce points run-completes"),
        "release_whole_l2": ("answers cancel grant release run-completes safety", ""),
        "release_unoccupied": ("answers aspect cancel grant lock release "
                               "run-completes safety", ""),
        "release_without_next": ("answers debounce grant lock points safety", ""),
        "free_latched": ("debounce release", ""),
        "no_debounce": ("answers debounce grant lock points safety", ""),
        "cancel_ignored": ("answers aspect cancel grant release run-completes safety", ""),
        "cancel_immediate": ("answers cancel lock release run-completes safety", ""),
        "cancel_keeps": ("answers cancel grant release run-completes safety", ""),
        "cancel_no_red": ("aspect cancel grant lock", ""),
        "green_on_point_loss": ("aspect", ""),
        "redrive_on_point_loss": ("points", ""),
        "green_again": ("aspect grant", ""),
        "cancel_lock_4s": ("answers cancel lock release run-completes safety", ""),
        "cancel_lock_forever": ("answers cancel grant release run-completes safety", ""),
        "always_refused": ("answers aspect cancel grant points release run-completes safety", ""),
        "accept_stay_red": ("aspect cancel grant run-completes safety", ""),
        "always_green": ("aspect cancel debounce grant release safety", "answers points"),
        "constant_example_table": ("answers aspect cancel grant points release "
                                   "run-completes safety", "lock"),
        "no_failed_answer": ("answers grant lock release", ""),
        "panel_right_answers_wrong": ("answers cancel debounce grant lock points "
                                      "release safety", ""),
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
    # scan 5 ms and 20 ms, points one after the other or both at once, waits before green
    # (0.9 s after the proof, both levels), a level 2 design that debounces both edges:
    # each end alone and the ends together (R-a).
    for level in (1, 2):
        for seed in SEEDS:
            plan = yard.draw(level, seed)
            for scan, serial, wait, both in itertools.product(
                    (5, 20), (False, True), (False, True), (False, True)):
                if level == 1 and both:
                    continue
                pol = yard.Policy(
                    scan_ms=scan, drive_serial=serial,
                    wait_before_green_us=(yard.WAIT_BEFORE_GREEN_US if wait else 0),
                    debounce_occ_us=(yard.DEBOUNCE_OCC_US if (level == 2 and both) else 0))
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


def test_no_debounce_fails_safety_on_every_seed():
    for seed in SEEDS:
        plan = yard.draw(2, seed)
        assert "safety" in yard.failed(yard.fly(plan, "no_debounce"), plan), seed


def test_release_without_next_fails_safety_on_every_seed():
    for seed in SEEDS:
        plan = yard.draw(2, seed)
        assert "safety" in yard.failed(yard.fly(plan, "release_without_next"), plan), seed


def test_the_long_flicker_request_is_refused_only_by_t1_lock():
    # At the long-flicker request R, AW and T1 have been free more than 1.4 s and every
    # other section and point is as the route needs: only T1's lock refuses it.
    for seed in SEEDS:
        plan = yard.draw(2, seed)
        step = next((i, st) for i, st in enumerate(plan.steps) if st.case == "next section free")
        i, st = step
        assert st.expect == "refused"
        for name in ["reference"] + list(yard.ALTERNATIVES[2]):
            lines = yard.fly(plan, name)
            A = yard._A(lines)
            req = next(r for r in A.reqs.values() if r["i"] == i)
            assert A.tc_at("T1", req["t"]) == 1
            assert A.tc_at("AW", req["t"]) == 1
            assert A.tc_free_duration("AW", req["t"]) >= 1_400_000
            assert A.tc_free_duration("T1", req["t"]) >= 1_400_000
            # T1 reads occupied again for 0.3 s at least before the short flicker
            edges = [(t, v) for (t, v) in A.tc_edges["T1"] if t > req["t"]]
            assert edges[0][1] == 0 and edges[1][1] == 1
            assert edges[1][0] - edges[0][0] >= 300_000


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
    # Seed 50084: a train leaves T1 4 ms after a request that T1's lock refuses anyway, so
    # the right answer does not change.
    for level in (1, 2):
        for seed in SEEDS + (50084,):
            plan = yard.draw(level, seed)
            for name in ["reference"] + list(yard.ALTERNATIVES[level]):
                lines = yard.fly(plan, name)
                rg = yard.rg_counts(lines, plan)
                assert rg["close"] == [], (level, seed, name, rg["close"])
                if rg["min_gap_us"] is not None:
                    assert rg["min_gap_us"] >= yard.REACT_US, (level, seed, name)
                if rg["min_after_us"] is not None:
                    assert rg["min_after_us"] >= yard.REACT_AFTER_US, (level, seed, name)
                sit = yard.situations(lines, plan)
                assert all(v > 0 for v in sit.values()), (level, seed, name, sit)


def test_rg_cancel_without_approach_has_no_8s_lock():
    # cancel with nobody in the approach gives the route back at once; the request 0.3 s
    # later is accepted and the 8 s lock does not follow.
    for seed in (134, 800):
        plan = yard.draw(2, seed)
        lines = yard.fly(plan, "reference")
        rg = yard.rg_counts(lines, plan)
        assert rg["close"] == [], (seed, rg["close"])
        assert rg["min_gap_us"] >= yard.REACT_US, (seed, rg["min_gap_us"])
        if rg["min_after_us"] is not None:
            assert rg["min_after_us"] >= yard.REACT_AFTER_US, (seed, rg["min_after_us"])
