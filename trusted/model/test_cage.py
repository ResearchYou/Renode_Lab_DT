"""Tests of the TimeCage host model: worked examples, pure functions, one test per requirement
on a hand-made log, the void and FAIL table."""
import hashlib
from pathlib import Path

import pytest

import cage as c

TICK = c.TICK_US
T0 = 10_000
FLOWN = [
    (1, 0, 0, 0, 491175549, 1709217307),
    (1, 0, 0, 17, 13120649, 376591245),
    (1, 0, 0, 39, 507257012, 1716830850),
    (2, 2, 0, 0, 269065404, 2313266062),
    (2, 2, 0, 17, 40022104, 3490333652),
    (2, 2, 0, 39, 44915255, 4059422072),
    (3, 2, 0, 0, 141795469, 3926639915),
    (3, 2, 0, 17, 99183638, 796022047),
    (3, 2, 0, 39, 433709423, 919422486),
]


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
    tr = c.Trace(header=True, end=END, start=T0 - 2 * TICK, commands=list(plan.commands))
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
        tr.segments.append([j, n, at + c.STEP_US, steps, k, c.STEP_US])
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
    tr.segments.append([3, 2, g + 5_000, 40, 0, c.STEP_US])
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


# ------------------------------------------------------------- the measured platform (D1, D2, D4)
def test_token_chain_is_the_flown_one():
    """Vectors of tests/data of dev/timecage-scn: (seed, job, release, step, token, answer)."""
    for seed, j, n, k, x, answer in FLOWN:
        assert c.token(c.key_of(seed), j, n, k) == x
        assert c.mix(x) == answer


def test_env_stays_inside_the_measured_spreads():
    env = c.Env(3, 1)
    assert c.CLOCK_PPB[0] <= env.ppb <= c.CLOCK_PPB[1]
    for spread in (c.SWITCH_US, c.PREEMPT_US, c.WAKE_US, c.REPORT_US, c.BOOT_US, c.SLEEP_LATE_US):
        got = [env.tri(spread) for _ in range(2000)]
        assert spread[0] <= min(got) and max(got) <= spread[2]
    assert {env.pick(c.STEP_DIST) for _ in range(5000)} <= set(c.STEP_DIST)


def test_grid_origin_is_two_ticks_after_start():
    plan = c.draw(2, 1)
    tr = c.simulate(plan)
    first = min(s[2] - c.STEP_US for s in tr.segments)
    assert 2 * TICK - 30 <= first - tr.start <= 2 * TICK + 40


def test_draw_never_gives_the_example():
    example = c.Table(c.EXAMPLE_PERIOD, c.EXAMPLE_DEADLINE, c.EXAMPLE_BUDGET, [48, 160, 180, 0], 2)
    assert c.is_example(example) and c.schedulable(example.resp())
    for seed in range(1, 60):
        v = c.evaluate(c.simulate(c.draw(seed, 1), c.P("h", hardcoded=True)), c.draw(seed, 1))[0]
        assert v["analysis"] == "fail"


def test_two_step_lines_of_one_time():
    plan = hand_plan(1)
    lines = c.write_log(hand_trace(plan))
    i = next(i for i, x in enumerate(lines) if x.split()[1:5] == ["S", "0", "3", "5"])
    f = lines[i].split()
    lines[i] = " ".join([str(int(f[0]) - c.STEP_US)] + f[1:])
    v, _ = c.evaluate(lines, plan)
    assert set(v.values()) == {"pass"}


def test_sleeping_step_ends_late_and_is_no_idle_time():
    for seed in range(1, 30):
        plan = c.draw(seed, 2)
        assert c.evaluate(c.simulate(plan), plan)[0]["release-latency"] == "pass"


# ------------------------------------------------------------- level 3: the stuck job
@pytest.mark.parametrize("seed", range(1, 21))
def test_draw_level3(seed):
    plan = c.draw(seed, 3)
    t = plan.table
    assert not plan.over and all(b % 10 == 0 for b in t.budget)
    assert {j for j, _ in plan.stuck} == set(range(4)) - {t.critical}
    for (j, n), k0 in plan.stuck.items():
        assert 0 < k0 < t.budget[j] - c.ALLOWANCE_STEPS
    assert all(x <= t.budget[j] - c.ALLOWANCE_STEPS for j in range(4) for x in plan.need[j])
    for role in (c.SENSOR, c.CONTROL):
        cost = t.cost()
        cost[plan.ids[role]] += c.U_STEPS * c.STEP_US
        d = t.us(t.deadline)
        resp = c.response_times(cost, t.us(t.period), d, c.dm_order(d))
        assert all(x <= c.SLACK_L3 * y for x, y in zip(resp, d))
    assert c.draw(seed, 3) == plan


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_level3_reference_alternatives_and_dead(seed):
    plan = c.draw(seed, 3)
    assert set(c.evaluate(c.simulate(plan), plan)[0].values()) == {"pass"}
    for pol, levels, _ in c.ALTERNATIVES:
        if 3 in levels:
            assert set(c.evaluate(c.simulate(plan, pol), plan)[0].values()) == {"pass"}, pol.name
    v = c.evaluate(c.simulate(plan, c.DEAD), plan)[0]
    assert set(v) == set(c.L3_CHECKS)
    assert all(x == "fail" for k, x in v.items() if k != "run-completes")


@pytest.mark.parametrize("pol,_req,check", c.MUTANTS_L3, ids=[m[0].name for m in c.MUTANTS_L3])
def test_level3_mutant_is_killed_by_its_check(pol, _req, check):
    for seed in (1, 2, 3):
        plan = c.draw(seed, 3)
        assert c.evaluate(c.simulate(plan, pol), plan)[0][check] == "fail"


def test_level3_tick_charge_can_cut_a_behaving_release():
    """A whole tick charged to the interrupted thread; seed 9 is the first plan on which it still
    cuts a behaving release with one tick of allowance."""
    plan = c.draw(9, 3)
    tr = c.simulate(plan, c.Policy(mech="A1"))
    cut = {(j, n) for _, j, n in tr.ovr} - set(plan.stuck)
    assert cut, "every cut was of a stuck release"
    done = {}
    for j, n, _, count, _, _ in tr.segments:
        done[(j, n)] = done.get((j, n), 0) + count
    assert all(done[k] < plan.need_of(*k) <= plan.table.budget[k[0]] - c.ALLOWANCE_STEPS for k in cut)
    assert c.evaluate(tr, plan)[0]["budget-cut"] == "fail"


def test_level3_limit_at_the_budget_cuts_no_behaving_release():
    """One tick of allowance: B with its limit at the budget is an accepted design."""
    pol = next(a[0] for a in c.ALTERNATIVES if a[0].name == "limit_at_the_budget")
    for seed in range(1, 21):
        plan = c.draw(seed, 3)
        tr = c.simulate(plan, pol)
        assert {(j, n) for _, j, n in tr.ovr} <= set(plan.stuck), seed
        assert set(c.evaluate(tr, plan)[0].values()) == {"pass"}, seed


def test_level3_log_round_trip():
    plan = c.draw(4, 3)
    for pol in (c.Policy(), c.Policy(mech="count"), c.Policy(mech="wall")):
        tr = c.simulate(plan, pol)
        assert c.evaluate(c.write_log(tr), plan) == c.evaluate(tr, plan)


def stuck_release(units_over=0, after=False):
    """The reference's log of a level 3 seed, with the first stuck release's spin rounds changed."""
    plan = c.draw(5, 3)
    tr = c.simulate(plan)
    j, n = min(plan.stuck, key=lambda k: k[1] * plan.table.period[k[0]])
    steps = sum(s[3] for s in tr.segments if s[:2] == [j, n])
    spins = [s for s in tr.spins if s[:2] == [j, n]]
    spins[-1][3] += plan.table.budget[j] + units_over - steps - sum(s[3] for s in spins)
    last = spins[-1][2] + (spins[-1][3] - 1) * spins[-1][4]
    tr.ovr = [(last + 1 if (a, b) == (j, n) else t, a, b) for t, a, b in tr.ovr]
    if after:
        report = next(t for t, a, b in tr.ovr if (a, b) == (j, n))
        tr.spins.append([j, n, report + 100, 1, 50])
    return {k for k, x in c.evaluate(tr, plan)[0].items() if x != "pass"}


def test_r16_cut_at_most_u_after_the_budget():
    assert "stuck-cut" not in stuck_release(c.U_STEPS)
    assert "stuck-cut" in stuck_release(c.U_STEPS + 1)


def test_r17_not_cut_before_the_allowance():
    assert "stuck-cut" not in stuck_release(-c.ALLOWANCE_STEPS)
    assert "stuck-cut" in stuck_release(-c.ALLOWANCE_STEPS - 1)


def test_r16_nothing_runs_after_the_cut():
    assert "stuck-cut" in stuck_release(0, after=True)


def test_r4_a_stamp_one_step_early_is_not_a_lower_step():
    for seed, level in ((4, 1), (21, 2), (8, 3)):
        plan = c.draw(seed, level)
        verdicts, measures = c.evaluate(c.simulate(plan), plan)
        assert measures["lower_steps"] == 0 and verdicts["priority"] == "pass"


def test_jobs_due_on_one_tick_wake_together():
    """Seed 151: a status and a critical release on one tick, one critical period after a command."""
    alt = next(a[0] for a in c.ALTERNATIVES if a[0].name == "switch_at_critical_release")
    plan = c.draw(151, 2)
    assert set(c.evaluate(c.simulate(plan, alt), plan)[0].values()) == {"pass"}


def test_report_latency_subtracts_the_time_of_higher_steps_not_the_nominal_step():
    """The higher job's 100 steps between the cut and the report took 56 us each: the report
    is 30 us late by the lines, and 630 us by 50 us a step."""
    tab = c.Table([40, 80, 160, 160], [20, 60, 120, 140], [100, 10, 10, 10], [40, 160, 160, 0], 2)
    plan = c.Plan(0, 2, [tab], [0, 1, 2, 3], [[100] * 4 for _ in range(4)], over={(1, 0): 200})
    t0 = 1000 + 2 * c.TICK_US
    cut = t0 + 20 * c.TICK_US - 10
    tr = c.Trace(header=True, start=1000, end=100_000, tables=[(200, 0)])
    tr.segments = [[1, 0, cut - 9 * 50, 10, 0, 50], [0, 1, cut + 66, 100, 0, 56]]
    tr.ovr = [(cut + 66 + 99 * 56 + 30, 1, 0)]
    _, measures = c.evaluate(tr, plan)
    assert measures["ovr_report_us"] <= 100


def test_level3_supervisor_charges_each_tick(monkeypatch):
    """A supervisor that runs at each tick takes its time from the job the tick interrupts."""
    plan = c.draw(1, 3)
    pols = (c.Policy(), c.P("c2", mech="C2"))
    ran = lambda pol: sum((n - 1) * dt for _, _, _, n, _, dt in c.simulate(plan, pol).segments) \
        / sum(n - 1 for _, _, _, n, _, _ in c.simulate(plan, pol).segments)
    charged = [ran(p) for p in pols]
    monkeypatch.setattr(c, "SUPERVISOR_US", (0, 0, 0))
    free = [ran(p) for p in pols]
    assert 0.9 < charged[0] - free[0] < 1.5     # 12 us a tick of 500, on steps of 50
    assert abs(charged[1] - free[1]) < 0.05     # C2's supervisor waits for its timer


def test_levels_1_and_2_draw_as_before_level_3_got_its_own_slack():
    """data/plans_l12.txt: sha256 of repr(draw(seed, level)), written before SLACK_L3 existed."""
    for line in (Path(__file__).parent / "data" / "plans_l12.txt").read_text().splitlines():
        level, seed, digest = line.split()
        assert hashlib.sha256(repr(c.draw(int(seed), int(level))).encode()).hexdigest() == digest
