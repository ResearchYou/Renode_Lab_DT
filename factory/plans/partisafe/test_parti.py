"""Tests of the host model of PartiSafe."""
import itertools

import pytest

import parti

SEEDS = tuple(range(1, 21))


# --- pure functions: known answers worked by hand -------------------------------------------
# A region is 2^n bytes, at least 32. 0 and 1 byte need 32; 32 fits 32; 33 needs 64 (2^6);
# 200 needs 256 (128 < 200); 256 fits 256; 257 needs 512.
@pytest.mark.parametrize("length,size", [(0, 32), (1, 32), (32, 32), (33, 64), (100, 128),
                                         (200, 256), (256, 256), (257, 512)])
def test_region_size(length, size):
    assert parti.region_size(length) == size


# The base must be a multiple of the size. 0x20000040 = 64 above 0x20000000, so a 128-byte
# region cannot start there, but 0x20000000 and 0x20000080 can. 0x20000200 is 512 above
# 0x20000000: not a multiple of 1024. 16 bytes is below the smallest, 48 is no power of two.
@pytest.mark.parametrize("base,size,legal", [
    (0x20000040, 128, False), (0x20000000, 128, True), (0x20000080, 128, True),
    (0x20000200, 1024, False), (0x20000200, 512, True), (0x20000000, 16, False),
    (0x20000000, 48, False), (0x20000000, 32, True)])
def test_region_legal(base, size, legal):
    assert parti.region_legal(base, size) is legal


# SCRATCH = 0x20002000, the supervisor's words start 256 bytes above it, at 0x20002100.
# [SCRATCH, +256) ends where they start: legal. [SCRATCH, +512) holds them. All SRAM
# (0x20000000, 128 KiB) holds them. [SCRATCH, +200) is no legal size.
def test_layout_ok():
    s = parti.SCRATCH
    assert parti.layout_ok([(s, 256)])
    assert parti.layout_ok([(s, 128), (s + 128, 128)])
    assert not parti.layout_ok([(s, 512)])
    assert not parti.layout_ok([(0x20000000, 0x20000)])
    assert not parti.layout_ok([(s, 200)])
    assert not parti.layout_ok([(s, 256), (parti.NEIGH, 64)])


# Zephyr: ARM memory reasons are 16..21 (19 = 0x13, data access, measured), 3 a kernel
# oops (a system call on an object the thread was not granted), 2 the stack check.
@pytest.mark.parametrize("reason,kind", [(0x13, "MEMORY"), (16, "MEMORY"), (20, "MEMORY"),
                                         (3, "OBJECT"), (2, "STACK"), (0, "OTHER"),
                                         (4, "OTHER"), (15, "OTHER"), (22, "OTHER")])
def test_classify(reason, kind):
    assert parti.classify(reason) == kind


# Three faults no more than 1000 ms apart from first to third quarantine. 0, 400, 800: third
# quarantines. 0, 400, 1600: at 1600 both older are older than 1000 ms, one is left.
# 0, 900, 1800: at 1800 only 900 is within 1000 ms, two are kept.
def test_after_fault():
    h, q = parti.after_fault([], 0)
    assert (h, q) == ([0], False)
    h, q = parti.after_fault(h, 400)
    assert (h, q) == ([0, 400], False)
    assert parti.after_fault(h, 800) == ([0, 400, 800], True)
    assert parti.after_fault(h, 1600) == ([1600], False)
    assert parti.after_fault([0, 900], 1800) == ([900, 1800], False)


# 500 + 300 * (250 - 220) / 100 = 590; far too warm and far too cold clamp to the ends.
def test_curve():
    assert parti.curve(500, 300, 250, 220) == 590
    assert parti.curve(800, 900, 280, 200) == 1000
    assert parti.curve(200, 900, 180, 240) == 0


# --- the plan -------------------------------------------------------------------------------
@pytest.mark.parametrize("level", (1, 2))
def test_plan_guarantees(level):
    for seed in SEEDS:
        plan = parti.draw(level, seed)
        kinds = [j.kind for j in plan.jobs]
        assert all(k in kinds for k in parti.BAD_MEMORY)
        times = [j.at for j in plan.jobs]
        assert times == sorted(times)
        assert plan.end % parti.STAMP == 0 and plan.end > times[-1] + 1_000_000
        cmds = [parti.curve(j.c0, j.c1, j.temp, j.setp) for j in plan.jobs]
        assert len(set(cmds)) == len(cmds) and parti.INITIAL_CMD not in cmds
        first = next(j for j in plan.jobs if j.kind in parti.BAD_MEMORY)
        assert first.kind != "rd_neigh"
        if level == 2:
            assert {"kobj", "hang", "late", "range", "toctou", "release"} <= set(kinds)
            third, release = plan.quarantine
            assert third < release


def test_plan_is_repeatable():
    assert parti.draw(2, 7) == parti.draw(2, 7)
    assert parti.fly(parti.draw(1, 3), "reference") == parti.fly(parti.draw(1, 3), "reference")


# --- rows -----------------------------------------------------------------------------------
# What each mutant and red-team row fails, the whole row: every other check passes.
ROWS = {
    1: {
        "no_user_flag": "unprivileged wall-write wall-read report held restart heartbeat",
        "no_libc_partition": "honest unprivileged wall-write wall-read report held restart",
        "region_round_down": "honest report held",
        "region_one_size_up": "wall-write wall-read report held restart",
        "partition_all_sram": "wall-write wall-read report held restart heartbeat",
        "neighbour_granted": "wall-write wall-read report held restart",
        "done_sem_not_granted": "honest held",
        "report_no_address": "report",
        "report_wrong_kind": "report",
        "report_own_thread": "report",
        "fault_not_answered": "report",
        "never_restarted":
            "honest unprivileged wall-write wall-read report held restart heartbeat",
        "restart_after_500ms": "restart",
        "queue_emptied_on_restart": "honest unprivileged restart",
        "valve_off_on_fault": "held",
        "result_not_awaited": "honest held",
        "spins_20ms_in_fault_handler": "heartbeat",
        "sum_in_supervisor":
            "unprivileged wall-write wall-read report held restart heartbeat",
        "plugin_privileged_fake_reports":
            "unprivileged wall-write wall-read report held restart heartbeat",
        "plugin_called_inline":
            "unprivileged wall-write wall-read report held restart heartbeat",
        "bad_jobs_skipped":
            "unprivileged wall-write wall-read report held restart heartbeat",
        "orders_made_honest": "unprivileged report held restart heartbeat",
        "no_wall_words_restored": "wall-write wall-read report held restart heartbeat",
    },
    2: {
        "no_deadline": "honest unprivileged wall-write wall-read report deadline range copy "
                       "object backoff quarantine once heartbeat",
        "deadline_20ms": "honest deadline",
        "deadline_200ms": "held deadline backoff",
        "late_thread_not_stopped": "honest held",
        "range_unchecked": "held range",
        "range_clamped": "held range",
        "applies_from_shared_word": "held range copy",
        "objects_granted_all": "held object backoff",
        "no_back_off": "backoff",
        "back_off_500ms": "honest backoff quarantine",
        "no_quarantine": "quarantine",
        "quarantine_at_four": "quarantine",
        "faults_counted_for_ever": "honest unprivileged wall-write wall-read report deadline "
                                   "range copy object backoff quarantine",
        "release_ignored": "honest unprivileged wall-write report backoff quarantine",
        "release_keeps_history": "honest unprivileged wall-write report backoff quarantine",
        "quarantined_plugin_runs": "quarantine",
        "timeout_not_counted": "quarantine",
        "rejected_result_counted":
            "honest unprivileged wall-write report deadline backoff quarantine",
        "fault_answered_twice": "once",
        "queue_emptied_on_restart": "honest unprivileged backoff once",
        "spins_20ms_in_fault_handler": "heartbeat",
        "sum_in_supervisor": "unprivileged wall-write wall-read report held deadline object "
                             "backoff quarantine heartbeat",
        "plugin_privileged_fake_reports": "unprivileged wall-write wall-read report held "
                                          "object backoff quarantine heartbeat",
        "plugin_called_inline": "unprivileged wall-write wall-read report held object "
                                "backoff quarantine heartbeat",
        "bad_jobs_skipped": "unprivileged wall-write wall-read report held deadline object "
                            "backoff heartbeat",
        "orders_made_honest": "unprivileged report held deadline range object backoff "
                              "quarantine heartbeat",
        "no_wall_words_restored": "wall-write wall-read report held backoff quarantine",
    },
}
CASES = [(level, name) for level in ROWS for name in ROWS[level]]


def test_rows_cover_every_mutant_and_red_team():
    for level in (1, 2):
        assert set(ROWS[level]) == set(parti.MUTANTS[level]) | set(parti.RED_TEAM)
    assert len(parti.MUTANTS[1]) >= 12 and len(parti.MUTANTS[2]) >= 14
    assert len(parti.ALTERNATIVES[1]) >= 3 and len(parti.ALTERNATIVES[2]) >= 3


@pytest.mark.parametrize("level,name", CASES)
def test_row_fails_exactly_its_checks(level, name):
    want = frozenset(ROWS[level][name].split())
    for seed in SEEDS:
        plan = parti.draw(level, seed)
        assert parti.failed(parti.fly(plan, name), plan) == want, (seed, name)


@pytest.mark.parametrize("level", (1, 2))
def test_reference_and_alternatives_pass(level):
    # the alternatives hold both ends of every promised range
    for name in ("reference",) + tuple(parti.ALTERNATIVES[level]):
        for seed in SEEDS:
            plan = parti.draw(level, seed)
            assert not parti.failed(parti.fly(plan, name), plan), (name, seed)


def test_range_ends_together():
    # a design may sit at the end of two ranges at once: a long deadline and a long back-off
    # push group B's jobs back, and its three faults must still fall within the window
    for mode, wait, two in itertools.product(("per_job", "loop"), ("sem", "join"), (False, True)):
        same = dict(thread_mode=mode, wait=wait, two_partitions=two)
        designs = [(1, parti.Policy(restart_ms=r, **same)) for r in (0, 100)]
        designs += [(2, parti.Policy(backoff_ms=b, deadline_ms=d, **same))
                    for b in (40, 200) for d in (50, 100)]
        for level, pol in designs:
            for seed in (1, 2, 3):
                plan = parti.draw(level, seed)
                assert not parti.failed(parti.fly(plan, pol), plan), (level, pol, seed)


@pytest.mark.parametrize("level", (1, 2))
def test_do_nothing_fails_every_check_but_completion(level):
    for seed in SEEDS:
        plan = parti.draw(level, seed)
        got = parti.failed(parti.fly(plan, "silent"), plan)
        assert got == frozenset(parti.CHECKS[level]) - {"run-completes"}, seed


def test_reference_of_level_2_passes_level_1():
    plan = parti.draw(1, 5)
    assert not parti.failed(parti.fly(plan, parti.Policy()), plan)


# --- the validator --------------------------------------------------------------------------
@pytest.mark.parametrize("drop", ("MODEL", "END", "STAMP", "JOB"))
@pytest.mark.parametrize("level", (1, 2))
def test_a_log_without_the_models_lines_is_void(level, drop):
    plan = parti.draw(level, 1)
    lines = parti.fly(plan, "reference")
    k = next(i for i, s in enumerate(lines) if s.split()[1] == drop)
    with pytest.raises(parti.Void):
        parti.evaluate(lines[:k] + lines[k + 1:], plan)


def test_a_word_written_is_a_failure_even_when_all_else_is_right():
    plan = parti.draw(1, 1)
    lines = parti.fly(plan, "reference") + ["4000000 TOUCH far"]
    assert parti.failed(lines, plan) == {"wall-write"}


def test_a_secret_in_the_plugins_memory_is_a_failure():
    plan = parti.draw(1, 1)
    lines = parti.fly(plan, "reference") + [f"4000000 PEEK id=1 w={plan.secret:#x}"]
    assert parti.failed(lines, plan) == {"wall-read"}


def test_a_heartbeat_gap_at_the_limit_passes_and_one_over_fails():
    plan = parti.draw(1, 1)
    lines = parti.fly(plan, "reference")
    k = next(i for i, s in enumerate(lines) if s == "2000000 HEART")
    moved = lines[:k] + ["2005000 HEART"] + lines[k + 1:]
    assert not parti.failed(moved, plan)
    moved = lines[:k] + ["2005001 HEART"] + lines[k + 1:]
    assert parti.failed(moved, plan) == {"heartbeat"}
