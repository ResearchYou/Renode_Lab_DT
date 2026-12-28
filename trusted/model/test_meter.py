# Copied into the tree in qt06 from the hub Renode_Lab_DT-factory at commit a6c3be5a
# (factory/plans/tickless/l2/test_meter.py).
"""Tests of the Tickless host model. pytest -q factory/plans/tickless"""
# Copy of QuietTick's trusted/model/test_meter.py at commit 8fe434aa (the tree of record).
# Changed for qt05: draw assertions for the deferred requests, and tests of the deferred-
# answer subject (parse, margins, wrong rows, alternatives, starter, host-invisible rows).
import pytest

import meter as M

SEEDS = range(1, 13)


def judge(level, design, seed):
    plan = M.draw(seed, level)
    lines = M.simulate(plan, design)
    verdicts, m = M.evaluate(lines, plan)
    return plan, lines, verdicts, m


# --- the pure functions ----------------------------------------------------------------------

def test_crc8_standard_value():
    assert M.crc8(b"123456789") == 0xF4
    assert M.crc8(b"") == 0


def test_request_round_trip_and_damage():
    for cmd, arg, nonce in ((1, 0, 0x1234), (2, 1500, 0xBEEF)):
        f = M.request_build(cmd, arg, nonce)
        assert len(f) == M.REQ_LEN and M.parse_request(f) == (cmd, arg, nonce)
        for i in range(len(f)):
            bad = bytearray(f)
            bad[i] ^= 0x10
            assert M.parse_request(bytes(bad)) is None


def test_answer_layout():
    f = M.build_answer(1, 0xBEEF, 187, -525)
    assert f.hex(" ") == "7f 01 ef be bb 00 00 00 f3 fd 41"
    assert M.parse_answer(f) == (1, 0xBEEF, 187, -525)
    assert M.parse_answer(f[:-1]) is None


@pytest.mark.parametrize("now,want", [(0, 3), (2, 3), (3, 2003), (2002, 2003), (2003, 4003), (6003, 8003)])
def test_grid_next_is_strictly_later(now, want):
    assert M.grid_next(3, 2000, now) == want


def test_grid_change_keeps_the_next_point():
    assert M.grid_change(3, 2000, 5000, 3000) == (6003, 3000)
    assert M.grid_change(3, 2000, 2002, 1600) == (2003, 1600)
    origin, period = M.grid_change(3, 2000, 5000, 3000)
    assert M.grid_next(origin, period, 5001) == 6003        # the pending point is not lost
    assert M.grid_next(origin, period, 6003) == 9003        # nor read twice


# --- the draws -------------------------------------------------------------------------------

@pytest.mark.parametrize("level", [1, 2])
def test_draw_holds_what_the_checks_need(level):
    for seed in range(1, 201):
        p = M.draw(seed, level)
        assert p == M.draw(seed, level)
        assert p.period_ms in M.PERIODS_MS and p.period_ms != 1000
        assert max(p.edges) < M.RUN_US - 200_000 and p.reqs[-1].t <= M.RUN_US - 200_000
        assert p.reqs[-1].t - max(p.edges) >= 50_000               # the last count is exact
        for a, b in zip(p.reqs, p.reqs[1:]):
            assert b.byte_times()[0] > a.t                         # frames do not overlap
        assert len({r.nonce for r in p.reqs}) == len(p.reqs)
        near = [r for r in p.reqs if r.tag == "edge"]
        assert near and all(min(abs(r.t - e) for e in p.edges) <= 4 for r in near)
        assert sum(r.tag == "quiet" for r in p.reqs) == 6
        assert p.windows
        stim = p.edges + [t for r in p.reqs for t in r.byte_times()]
        for a, b in p.windows:
            assert b - a >= 600_000 and not any(a <= t <= b for t in stim)
        gaps = sorted(y - x for x, y in zip(p.edges, p.edges[1:]))
        assert sum(g <= 3 for g in gaps) >= 6                       # pairs closer than a wake
        # a stretch without a request holds more pulses than the register
        marks = [0.0] + [r.t for r in p.reqs]
        assert max(sum(a < e <= b for e in p.edges) for a, b in zip(marks, marks[1:])) > M.PENDING_MAX
        if level == 2:
            c = p.command
            assert c and c.arg == p.new_period_ms != p.period_ms
            assert p.period_ms % p.new_period_ms
            d = (c.t - M.origin_us(p.call_us)) % (p.period_ms * 1000)
            assert 30_000 < d < p.period_ms * 1000 - 30_000
            defs = [r for r in p.reqs if r.cmd == M.CMD_DEFER]
            assert len(defs) == 2 and all(r.tag == "defer" for r in defs)
            assert all(int(r.t) % 500 == 250 for r in defs)
            d0, d1 = defs
            assert d1.t < d0.t + d0.arg * 1000                 # the two pending windows overlap
            assert any(r.tag == "quiet" and d1.t < r.t < min(d0.t + d0.arg * 1000,
                                                              d1.t + d1.arg * 1000)
                       for r in p.reqs)                        # a request arrives while both pend
        else:
            assert p.command is None
            assert not [r for r in p.reqs if r.cmd == M.CMD_DEFER]


# --- the reference and the log ---------------------------------------------------------------

@pytest.mark.parametrize("level", [1, 2])
def test_reference_passes(level):
    for seed in SEEDS:
        _, _, v, m = judge(level, M.reference(level), seed)
        assert M.failed(v) == [], (seed, v)


def test_log_written_and_read_back(tmp_path):
    plan, lines, v, m = judge(2, M.reference(2), 3)
    f = tmp_path / "peer.log"
    f.write_text("\n".join(lines) + "\n")
    assert M.evaluate(f.read_text().splitlines(), plan) == (v, m)


def test_log_is_ordered_in_time():
    _, lines, _, _ = judge(2, M.reference(2), 4)
    times = [float(x.split()[0]) for x in lines]
    assert times == sorted(times)


def test_truncated_log_is_void():
    plan, lines, _, _ = judge(1, M.reference(1), 1)
    v, _ = M.evaluate(lines[: len(lines) // 2], plan)
    assert {r for r, _ in v.values()} == {"void"}


def test_missing_trusted_event_is_void_and_missing_firmware_event_is_fail():
    plan, lines, _, _ = judge(1, M.reference(1), 1)
    no_req = [x for x in lines if " REQ i=3 " not in x]
    v, _ = M.evaluate(no_req, plan)
    assert v["answers"][0] == "void"
    ans = [i for i, x in enumerate(lines) if " ANS " in x]
    v, _ = M.evaluate(lines[: ans[2]] + lines[ans[2] + 1 :], plan)
    assert v["answers"][0] == "fail" and v["answer-deadline"][0] == "fail"
    v, _ = M.evaluate([x for x in lines if " START" not in x], plan)
    assert v["temp-grid"][0] == "fail"


# --- wrong firmware --------------------------------------------------------------------------

@pytest.mark.parametrize("level", [1, 2])
def test_every_mutant_fails_its_named_check(level):
    names = [d.name for d in M.mutants(level)]
    assert len(names) == len(set(names)) and len(names) >= 12
    for d in M.mutants(level):
        for seed in SEEDS:
            _, _, v, _ = judge(level, d, seed)
            if d.name == "defer_poll_1ms":
                # qt06 repair: its due is counted from the parse tick; the twin fails
                # deferred-deadline on every seed, idle-cost only where polling fills enough
                # of a kept quiet window (qt06-variants seeds 1,2 fail both; qt06-poll5 fails
                # deferred-deadline only).
                assert v["deferred-deadline"][0] == "fail", (d.name, seed, v)
            else:
                assert v[M.KILLER[d.name]][0] == "fail", (d.name, seed, v)


def test_level_2_has_its_own_twelve():
    own = {d.name for d in M.mutants(2)} - {d.name for d in M.mutants(1)}
    assert len(own) >= 12


def test_mutants_are_alive_and_do_what_the_name_says():
    """A share of 1.000 says nothing about a mutant that never ran (LEDGER, 27 Dec 12:28)."""
    by = {d.name: d for d in M.mutants(2)}
    for name, d in by.items():
        plan, lines, _, _ = judge(2, d, 2)
        log = M.parse_log(lines)
        if name == "yield_poller":
            assert log["cut"]           # stopped on purpose: D3
            continue
        assert log["start"] is not None and log["temprd"] and log["ans"], name

    def log_of(name, seed=2):
        plan, lines, _, _ = judge(2, by[name], seed)
        return plan, M.parse_log(lines)

    plan, log = log_of("pulse_counted_twice")
    assert M.parse_answer(log["ans"][-1][1])[2] > len(plan.edges)
    plan, log = log_of("count_once_per_interrupt")
    assert M.parse_answer(log["ans"][-1][1])[2] < len(plan.edges)
    plan, log = log_of("period_change_ignored")
    assert [t for t, _ in log["temprd"]][-1] - [t for t, _ in log["temprd"]][-2] == pytest.approx(
        plan.period_ms * 1000, abs=50)
    plan, log = log_of("old_timer_left_armed")
    _, ref, _, _ = judge(2, M.reference(2), 2)
    assert len(log["temprd"]) > len(M.parse_log(ref)["temprd"])
    plan, log = log_of("relative_sleep")
    assert len(log["temprd"]) >= 8


def test_spinning_firmware_is_stopped_at_the_first_sample():
    for level in (1, 2):
        _, lines, v, _ = judge(level, M.mutant(level, "y", rx="yield"), 1)
        log = M.parse_log(lines)
        assert log["cut"] and log["cut"][0] == M.SAMPLE_US
        assert v["idle-cost"][0] == "fail" and v["run-completes"][0] == "pass"
        assert log["end"] == M.RUN_US and len(log["sample"]) == M.RUN_US // M.SAMPLE_US


def test_nothing_done_fails_every_behaviour_check():
    for level in (1, 2):
        checks = M.CHECKS_L1 if level == 1 else M.CHECKS_L2
        for d in M.dead_designs(level):
            for seed in SEEDS:
                _, _, v, _ = judge(level, d, seed)
                assert M.failed(v) == sorted(checks), (d.name, seed, v)
                assert v["run-completes"][0] == "pass"


# --- what build step 1 measured --------------------------------------------------------------

def near(level, name):
    return next(d for d in M.neighbours(level) if d.name == name)


def test_the_given_start_keeps_the_grid_wherever_it_is_called():
    ref = M.reference(1)
    plan = M.draw(1, 1)
    early, late_callers = [], []
    for call in (106.0, 499.0, 500.0, 750.0, 999.0, 1400.0):
        plan.call_us = call
        _, m = M.evaluate(M.simulate(plan, ref), plan)
        early.append(m["grid_early"])
        v, m = M.evaluate(M.simulate(plan, near(1, "start_without_tick_wait")), plan)
        late_callers.append((m["grid_early"], v["temp-grid"][0]))
    assert max(early) - min(early) < 1 and max(early) < 0.75 * M.GRID_EARLY_US
    # without the wait the call's phase comes on top of the drift
    assert any(result == "fail" for _, result in late_callers), late_callers


def test_a_parked_main_passes_level_1_and_fails_only_idle_cost_at_level_2():
    d1, d2 = near(1, "main_parks_in_empty_loop"), M.mutant(2, "main_parks_in_empty_loop", parked=True)
    for seed in SEEDS:
        assert M.failed(judge(1, d1, seed)[2]) == []
        _, _, v, m = judge(2, d2, seed)
        assert M.failed(v) == ["idle-cost"] and m["idle"] > 1.25 * M.IDLE_L2_INSTR_S


def test_a_halted_firmware_is_not_counted():
    _, lines, v, m = judge(1, M.dead_designs(1)[1], 1)
    log = M.parse_log(lines)
    assert not log["cut"] and len({n for _, n in log["sample"]}) == 1
    assert v["idle-cost"][0] == "fail" and "asleep" in v["idle-cost"][1]


@pytest.mark.parametrize("name,passes", [("timer_100ms", True), ("timer_50ms", True), ("timer_20ms", False),
                                         ("timer_10ms", False)])
def test_level_2_idle_limit_is_a_quarter_from_the_timers(name, passes):
    for seed in SEEDS:
        _, _, v, m = judge(2, near(2, name), seed)
        assert (v["idle-cost"][0] == "pass") == passes
        assert abs(m["idle"] - M.IDLE_L2_INSTR_S) >= 0.25 * M.IDLE_L2_INSTR_S, (seed, m["idle"])


def test_cost_a_pulse_accepts_prints_and_fails_growing_work():
    for seed in SEEDS:
        for name in ("work_item_print_20b", "isr_print_60b", "work_item_print_60b"):
            _, _, v, m = judge(2, near(2, name), seed)
            assert v["pulse-cost"][0] == "pass", name
        assert judge(2, near(2, "work_item_print_20b"), seed)[3]["edge_cost"] <= 0.75 * M.EDGE_LIMIT_INSTR
        assert judge(2, near(2, "work_grows_with_history"), seed)[3]["edge_cost"] >= 1.25 * M.EDGE_LIMIT_INSTR


@pytest.mark.parametrize("name", ["lock_over_busy_wait_1ms", "lock_over_busy_wait_5ms"])
def test_a_lock_over_a_busy_wait_per_pulse_is_stopped_by_the_cap(name):
    """Why the masked-sleep mutant is gone: what a lock long enough to matter does is spin."""
    _, lines, v, _ = judge(2, near(2, name), 1)
    assert M.parse_log(lines)["cut"] and v["idle-cost"][0] == "fail"


# --- accepted alternatives -------------------------------------------------------------------

@pytest.mark.parametrize("level", [1, 2])
def test_alternatives_pass_and_differ_from_the_reference(level):
    alts = M.alternatives(level)
    assert len(alts) >= 3
    for d, _ in alts:
        for seed in SEEDS:
            plan, lines, v, _ = judge(level, d, seed)
            assert M.failed(v) == [], (d.name, seed, v)
            assert lines != M.simulate(plan, M.reference(level)), d.name


def test_weights_cover_the_checks():
    assert set(M.CHECK_ALL) | {"build", "host-tests"} == set(M.WEIGHTS)


# --- the level 2 second subject: deferred answers (S3) --------------------------------------

def test_parse_request_accepts_the_defer_command():
    f = M.request_build(M.CMD_DEFER, 350, 0x4321)
    assert M.parse_request(f) == (M.CMD_DEFER, 350, 0x4321)
    a = M.build_answer(M.CMD_DEFER, 0x4321, 12, -100)
    assert M.parse_answer(a) == (M.CMD_DEFER, 0x4321, 12, -100)


def test_deferred_reference_is_inside_the_window_and_margins():
    for seed in list(range(1, 13)) + list(range(50001, 50013)):
        _, _, v, m = judge(2, M.reference(2), seed)
        assert M.failed(v) == [], (seed, v)
        assert m["defer_min"] >= 0, (seed, m["defer_min"])
        assert m["defer_max"] <= 0.75 * M.DEFER_WINDOW_US, (seed, m["defer_max"])
        assert m["defer_max"] >= 0.25 * M.DEFER_WINDOW_US        # not on the late limit either


def test_every_deferred_wrong_row_fails_its_named_check():
    names = [d.name for d in M.mutants(2) if d.name.startswith("defer_")]
    assert len(names) >= 8
    for d in M.mutants(2):
        if not d.name.startswith("defer_"):
            continue
        for seed in SEEDS:
            _, _, v, m = judge(2, d, seed)
            assert M.failed(v), (d.name, seed, v)
            if d.name == "defer_poll_1ms":
                assert v["deferred-deadline"][0] == "fail", (d.name, seed, v)
            else:
                assert v[M.KILLER[d.name]][0] == "fail", (d.name, seed, v)
            if d.name == "defer_late_past_window":
                assert m["defer_late"] >= 1.25 * M.DEFER_WINDOW_US, (seed, m["defer_late"])
            if d.name == "defer_no_tick_pad":
                assert m["defer_early"] > 100, (seed, m["defer_early"])


def test_deferred_alternatives_pass_and_differ():
    alts = [d for d, _ in M.alternatives(2) if d.name == "defer_one_tick_pad"]
    assert alts
    for d in alts:
        for seed in SEEDS:
            plan, lines, v, m = judge(2, d, seed)
            assert M.failed(v) == [], (d.name, seed, v)
            assert lines != M.simulate(plan, M.reference(2)), d.name
    # the one-tick pad answers sooner than the reference
    _, _, _, mr = judge(2, M.reference(2), 1)
    _, _, _, ma = judge(2, alts[0], 1)
    assert ma["defer_max"] < mr["defer_max"]


def test_level_2_starter_fails_a_new_check_with_one_set_over_seeds():
    sets = set()
    for seed in list(range(1, 13)) + list(range(50001, 50013)):
        _, _, v, _ = judge(2, M.starter(2), seed)
        sets.add(tuple(M.failed(v)))
        assert "deferred-deadline" in M.failed(v)
    assert len(sets) == 1, sets


def test_deferred_workqueue_margin_is_at_least_25_percent():
    alt = next(d for d, _ in M.alternatives(2) if d.name == "workqueue_and_msgq")
    for seed in SEEDS:
        _, _, v, m = judge(2, alt, seed)
        assert M.failed(v) == []
        assert m["defer_max"] <= 0.75 * M.DEFER_WINDOW_US, (seed, m["defer_max"])


def test_deferred_and_poll_repairs_match_the_twin_measurements():
    # F1 qt06-ref20: answer 20/21/23 us after the due tick -> defer offset 787..790 us
    for seed in (1, 2):
        _, _, v, m = judge(2, M.reference(2), seed)
        assert M.failed(v) == []
        assert 780 <= m["defer_min"] <= 795 and 780 <= m["defer_max"] <= 795, (seed, m)
    # F2 qt06-variants: defer_one_tick_pad 286..289 us after t
    alt = next(d for d, _ in M.alternatives(2) if d.name == "defer_one_tick_pad")
    for seed in (1, 2):
        _, _, v, m = judge(2, alt, seed)
        assert M.failed(v) == []
        assert 280 <= m["defer_min"] <= 295, (seed, m)
    # F3 qt06-variants seeds 1,2 and qt06-poll5 seed 5: idle 19 939 / 20 280 / 17 211,
    # poll answer up to 3486 / 2983 / 2459 us after t
    poll = next(d for d in M.mutants(2) if d.name == "defer_poll_1ms")
    for seed, want_idle, want_max in ((1, 19939, 3486), (2, 20280, 2983), (5, 17211, 2459)):
        _, _, v, m = judge(2, poll, seed)
        assert abs(m["idle"] - want_idle) < 400, (seed, m["idle"])
        assert abs(m["defer_max"] - want_max) < 400, (seed, m["defer_max"])
        assert v["deferred-deadline"][0] == "fail", (seed, v)


def test_deferred_host_invisible_rows_fail_run_checks():
    by = {d.name: d for d in M.mutants(2)}
    for name, check in (("defer_poll_1ms", "idle-cost"), ("defer_blocks_other", "answer-deadline")):
        for seed in SEEDS:
            _, _, v, _ = judge(2, by[name], seed)
            if name == "defer_poll_1ms":
                assert v["deferred-deadline"][0] == "fail", (name, seed, v)
                if seed in (1, 2):
                    assert v["idle-cost"][0] == "fail", (name, seed, v)
            else:
                assert v[check][0] == "fail", (name, seed, v)
