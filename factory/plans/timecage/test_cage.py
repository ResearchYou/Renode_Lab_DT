"""Tests of the TimeCage host model: worked examples, pure functions, one test per requirement
on a hand-made log, the void and FAIL table."""
import pytest

import cage as c

TICK = c.TICK_US
T0 = 10_000


# ------------------------------------------------------------- the pure functions
def test_dm_order():
    assert c.dm_order([48, 30, 130, 240]) == [1, 0, 2, 3]
    assert c.dm_order([40, 80, 60, 400]) == [0, 2, 1, 3]
    assert c.dm_order([200, 100, 50, 25]) == [3, 2, 1, 0]


PERIOD_US = [24000, 40000, 90000, 200000]
DEADLINE_US = [24000, 15000, 65000, 120000]


@pytest.mark.parametrize("cost,resp", [
    ([5000, 5500, 7000, 13000], [10500, 5500, 17500, 35500]),
    ([5000, 9000, 7000, 13000], [14000, 9000, 21000, 39000]),
    ([12000, 5500, 7000, 13000], [17500, 5500, 36500, 67000]),
])
def test_response_times_examples(cost, resp):
    assert c.response_times(cost, PERIOD_US, DEADLINE_US, [1, 0, 2, 3]) == resp
    assert c.schedulable(resp)


def test_response_times_unschedulable():
    r = c.response_times([20000, 9000, 7000, 13000], PERIOD_US, DEADLINE_US, [1, 0, 2, 3])
    assert r[0] == c.INF_R and not c.schedulable(r)


def test_release_arithmetic():
    assert c.next_index(999, 1000, 48) == 0
    assert c.next_index(1000, 1000, 48) == 1
    assert c.next_index(1047, 1000, 48) == 1
    assert c.next_index(1096, 1000, 48) == 3
    assert c.release_tick(1000, 48, 3) == 1144


def test_release_owed():
    assert not c.release_owed(80, 160, 3)
    assert c.release_owed(80, 160, 4)
    assert not c.release_owed(400, 0, 7)
    assert c.release_owed(400, 400, 7)


def test_window():
    h, trips = [], []
    for now in (1_000_000, 1_050_000, 1_300_000, 1_340_000, 1_390_000):
        h, trip = c.window_push(h, now, 200_000, 3)
        trips.append(trip)
    assert trips == [False, False, False, False, True]
    assert c.window_push([0, 100], 200, 200, 3)[1]          # exactly the window counts


# ------------------------------------------------------------- the draws
@pytest.mark.parametrize("seed", range(1, 41))
def test_draw(seed):
    p = c.draw(seed, 2)
    t = p.table
    ctl, al = p.ids[c.CONTROL], p.ids[c.ALARM]
    r = t.resp()
    assert all(x <= c.SLACK * d for x, d in zip(r, t.us(t.deadline)))
    assert any(d < per for d, per in zip(t.deadline, t.period))
    assert t.period[al] > t.period[ctl] and t.critical == al
    assert c.dm_order(t.deadline) != sorted(range(4), key=lambda j: t.period[j])
    assert c.dm_order(t.deadline) != sorted(range(4), key=lambda j: t.budget[j])
    assert 1 <= len(p.tables) - 1 <= 2 and not any(c.schedulable(b.resp()) for b in p.tables[:-1])
    assert all(t.budget[j] < n <= t.budget[j] + 10_000 for (j, _), n in p.over.items())
    assert c.draw(seed, 2) == p


@pytest.mark.parametrize("seed,level", [(1, 1), (2, 2), (3, 2)])
def test_log_round_trip(seed, level):
    plan = c.draw(seed, level)
    for pol in (c.Policy(), c.Policy(budget="wall"), c.Policy(exec_="boundary")):
        tr = c.simulate(plan, pol)
        assert c.evaluate(c.write_log(tr), plan) == c.evaluate(tr, plan)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_reference_and_dead(seed):
    for level in (1, 2):
        plan = c.draw(seed, level)
        assert set(c.evaluate(c.simulate(plan), plan)[0].values()) == {"pass"}
        v = c.evaluate(c.simulate(plan, c.DEAD), plan)[0]
        assert all(x == "fail" for k, x in v.items() if k != "run-completes")


# ------------------------------------------------------------- the hand-made log
# Four jobs, periods 10/20/40/80 ms, budgets 1/1.5/2/2 ms; job 2 is critical; in emergency
# job 1 runs every 40 ms and job 3 is dropped. Nothing ever preempts: the releases of one
# instant run one after the other, which is deadline-monotonic order.
TABLE = c.Table([20, 40, 80, 160], [20, 30, 80, 160], [20, 30, 40, 40], [20, 80, 80, 0], 2)
BAD_TABLE = c.Table(TABLE.period, TABLE.deadline, [20, 30, 40, 1300], TABLE.emerg, 2)
END = 600_000
RETURN_AT = 310_000


def hand_plan(level=2):
    need = [[TABLE.budget[j]] * 80 for j in range(4)]
    plan = c.Plan(0, level, [BAD_TABLE, TABLE], [0, 1, 2, 3], need, k=2, window_us=200_000)
    if level == 2:
        plan.over = {(1, 4): 500, (1, 5): 500}       # the second one trips the emergency table
        plan.block = {(3, 0): 85_000}                # job 3 misses its first deadline
        plan.commands = [(RETURN_AT, 0)]
    return plan


def hand_trace(plan, skip=(), shift=None, cost=None, swap=False):
    """The log a correct firmware leaves. skip: releases not run; shift: {(j, n): us later};
    cost: {(j, n): steps run}; swap: job 1 before job 0 at every instant."""
    shift, cost = shift or {}, cost or {}
    tr = c.Trace(header=True, end=END, start=T0, commands=list(plan.commands))
    tr.tables = [(5_000, 0), (5_200, 1)]
    for seq, t in enumerate(plan.tables):
        d = t.us(t.deadline)
        order = c.dm_order(d)
        r = c.response_times(t.cost(), t.us(t.period), d, order)
        tr.analyses.append((5_100 + 200 * seq, seq, tuple(order), tuple(r), int(c.schedulable(r))))
    emergency = (110_000, RETURN_AT) if plan.level == 2 else (END, END)
    todo = []
    for tick in range(0, END // TICK, 20):
        g = T0 + tick * TICK
        for j in ([1, 0, 2, 3] if swap else [0, 1, 2, 3]):
            per = TABLE.period[j]
            if tick % per:
                continue
            n = tick // per
            mode = TABLE.emerg[j] if emergency[0] < g < emergency[1] else per
            if c.release_owed(per, mode, n) and (j, n) not in skip:
                todo.append((g + shift.get((j, n), 0), j, n))
    busy, blocked, waiting = T0, None, []

    def run(j, n, at, steps, k=0):
        tr.begins.append((at, j, n)) if k == 0 else None
        tr.segments.append([j, n, at + c.STEP_US, steps, k])
        return at + steps * c.STEP_US

    for g, j, n in todo:
        if blocked and max(busy, g) >= blocked[0]:
            busy = run(3, blocked[1], max(busy, blocked[0]), blocked[2], 1)
            blocked = None
            for w in waiting:
                busy = finish_release(plan, tr, run, busy, *w)
            waiting = []
        if blocked and j == 3:
            waiting.append((j, n, cost.get((j, n))))
            continue
        start = max(busy, g + 10)
        if (j, n) in plan.block:
            busy = run(j, n, start, 1)
            until = g + plan.block[(j, n)]
            tr.blocks.append((busy, j, n, until))
            tr.miss.append((until + 40 * c.STEP_US, j, n))
            blocked = (until, n, cost.get((j, n), TABLE.budget[j]) - 1)
            continue
        busy = finish_release(plan, tr, run, start, j, n, cost.get((j, n)))
    return tr


def finish_release(plan, tr, run, at, j, n, steps):
    if steps is None:
        steps = min(plan.need_of(j, n), TABLE.budget[j])
    end = run(j, n, at, steps)
    if (j, n) in plan.over:
        tr.ovr.append((end + 2, j, n))
    return end


def fails(tr, plan):
    v, _ = c.evaluate(c.write_log(tr), plan)
    return {k for k, x in v.items() if x != "pass"}


def test_hand_log_accepted():
    for level in (1, 2):
        plan = hand_plan(level)
        assert fails(hand_trace(plan), plan) == set()


def test_r1_release_latency():
    plan = hand_plan(1)
    assert "release-latency" in fails(hand_trace(plan, shift={(0, 7): 1_000}), plan)


def test_r1_early_release():
    plan = hand_plan(1)
    assert "release-once" in fails(hand_trace(plan, shift={(0, 7): -1_000}), plan)


def test_r2_exactly_once():
    plan = hand_plan(1)
    assert "release-once" in fails(hand_trace(plan, skip={(0, 7)}), plan)
    assert "release-once" in fails(hand_trace(plan, cost={(0, 7): 19}), plan)
    tr = hand_trace(plan)
    tr.extra = 1
    assert "release-once" in fails(tr, plan)


def test_r3_deadline():
    plan = hand_plan(1)
    assert "deadline" in fails(hand_trace(plan, shift={(0, 7): 9_500}), plan)


def test_r4_priority():
    plan = hand_plan(1)
    assert "priority" in fails(hand_trace(plan, swap=True), plan)


def test_r5_analysis_numbers():
    plan = hand_plan(1)
    tr = hand_trace(plan)
    t, seq, order, resp, ok = tr.analyses[1]
    tr.analyses[1] = (t, seq, order, (resp[0], resp[1] - 50) + resp[2:], ok)
    assert fails(tr, plan) == {"analysis"}


def test_r6_unschedulable_refused():
    assert not c.schedulable(BAD_TABLE.resp()) and c.schedulable(TABLE.resp())
    plan = hand_plan(1)
    tr = hand_trace(plan)
    t, seq, order, resp, _ = tr.analyses[0]
    tr.analyses[0] = (t, seq, order, resp, 1)
    assert fails(tr, plan) == {"analysis"}


def test_r7_run_cost():
    plan = hand_plan(1)
    tr = hand_trace(plan)
    tr.flood = True
    assert fails(tr, plan) == {"run-completes"}


def test_r8_budget_cut():
    plan = hand_plan()
    assert "budget-cut" in fails(hand_trace(plan, cost={(1, 4): 30 + c.ALLOW_STEPS + 1}), plan)
    assert "budget-cut" not in fails(hand_trace(plan, cost={(1, 4): 30 + c.ALLOW_STEPS}), plan)
    assert "budget-cut" in fails(hand_trace(plan, cost={(1, 4): 29}), plan)


def test_r9_overrun_report():
    plan = hand_plan()
    tr = hand_trace(plan)
    tr.ovr.pop()
    assert fails(tr, plan) == {"overrun-report"}
    tr = hand_trace(plan)
    t, j, n = tr.ovr[0]
    tr.ovr[0] = (t, j, n + 1)
    assert fails(tr, plan) == {"overrun-report"}
    tr = hand_trace(plan)
    tr.ovr[0] = (t + 600, j, n)
    assert fails(tr, plan) == {"overrun-report"}


def test_r10_next_release_after_cut():
    plan = hand_plan()
    plan.over = {(1, 2): 500, (1, 5): 500}             # too far apart for k = 2 to matter
    plan.window_us = 10_000
    assert "release-once" in fails(hand_trace(plan, skip={(1, 3)}), plan)


def test_r11_critical_deadline():
    plan = hand_plan()
    assert "critical-deadline" in fails(hand_trace(plan, shift={(2, 3): 39_000}), plan)


def test_r12_emergency_table():
    plan = hand_plan()
    tr = hand_trace(plan)
    g = T0 + 160_000                                   # job 3 release 2 falls in the emergency
    tr.segments.append([3, 2, g + 5_000, 40, 0])
    tr.segments.sort(key=lambda s: s[2])
    assert "mode-change" in fails(tr, plan)


def test_r13_nothing_lost_at_the_change():
    plan = hand_plan()
    got = fails(hand_trace(plan, skip={(2, 3)}), plan)   # g = 120 ms, just after the switch
    assert {"release-once", "critical-deadline"} <= got


def test_r14_return():
    plan = hand_plan()
    assert "mode-return" in fails(hand_trace(plan, skip={(3, 5)}), plan)


def test_r15_miss_report():
    plan = hand_plan()
    tr = hand_trace(plan)
    tr.miss = []
    assert fails(tr, plan) == {"miss-report"}
    tr = hand_trace(plan)
    tr.miss.append((200_000, 0, 3))
    assert fails(tr, plan) == {"miss-report"}


# ------------------------------------------------------------- void and FAIL
def lines_without(plan, event):
    return [x for x in c.write_log(hand_trace(plan)) if x.split()[1] != event]


@pytest.mark.parametrize("event", ["MODEL", "TABLE", "CMD", "END"])
def test_missing_trusted_event_is_void(event):
    plan = hand_plan()
    v, _ = c.evaluate(lines_without(plan, event), plan)
    assert set(v.values()) == {"void"}


@pytest.mark.parametrize("event", ["AN", "START", "S", "OVR", "MISS"])
def test_missing_firmware_event_is_fail(event):
    plan = hand_plan()
    v, _ = c.evaluate(lines_without(plan, event), plan)
    assert "fail" in v.values() and "void" not in v.values()


@pytest.mark.parametrize("fraction", [0.1, 0.5, 0.99])
def test_truncated_log_is_void(fraction):
    plan = c.draw(1, 2)
    lines = c.write_log(c.simulate(plan))
    v, _ = c.evaluate(lines[:int(len(lines) * fraction)], plan)
    assert set(v.values()) == {"void"}
