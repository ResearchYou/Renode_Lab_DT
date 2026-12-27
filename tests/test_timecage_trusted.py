"""The trusted side of TimeCage against small excerpts of flown logs (tests/data).

cage.py is the scenario's copy, trusted/model.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).resolve().parent / "data"
sys.path.insert(0, str(ROOT / "trusted/tools"))
import gen_plan  # noqa: E402  (puts trusted/model on sys.path)
import cage  # noqa: E402
ITERS = 1000


def flown(seed):
    lines = (DATA / f"flown_seed{seed}.txt").read_text().splitlines()
    tokens = [tuple(map(int, x.split()[1:])) for x in lines if x.startswith("TOK ")]
    log = [x for x in lines if x and x[0].isdigit()]
    return tokens, log


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_flown_chain_is_the_python_chain(seed):
    tokens, log = flown(seed)
    assert len(tokens) == 40
    for j, n, k, x, answer in tokens:
        assert x == cage.token(cage.key_of(seed), j, n, k)
        assert answer == cage.mix(x, ITERS)
    steps = [tuple(map(int, line.split()[2:])) for line in log if line.split()[1] == "S"]
    assert steps[: len(tokens)] == [t[:3] for t in tokens]


def test_another_key_gives_another_chain():
    j, n, k, x, _ = flown(1)[0][0]
    assert x != cage.token(cage.key_of(2), j, n, k)


@pytest.mark.parametrize("level", [1, 2, 3])
def test_plan_holds_the_draw(level):
    plan = cage.draw(7, level)
    lines = gen_plan.plan_lines(plan, iters=ITERS, end_us=cage.RUN_US, step_us=cage.STEP_US)
    assert lines[0] == "TCPLAN 1" and lines[-1] == "END"
    rows = [x.split() for x in lines[1:-1]]
    tables = [list(map(int, r[1:])) for r in rows if r[0] == "table"]
    assert len(tables) == len(plan.tables)
    assert tables[-1] == [*plan.table.period, *plan.table.deadline, *plan.table.budget,
                          *plan.table.emerg, plan.table.critical]
    need = {int(r[1]): list(map(int, r[2:])) for r in rows if r[0] == "need"}
    assert need == dict(enumerate(plan.need))
    assert {(int(r[1]), int(r[2])): int(r[3]) for r in rows if r[0] == "over"} == plan.over
    assert {(int(r[1]), int(r[2])): int(r[3]) for r in rows if r[0] == "spin"} == plan.stuck
    assert {(int(r[1]), int(r[2])): int(r[3]) for r in rows if r[0] == "block"} == plan.block
    assert [(int(r[1]), int(r[2])) for r in rows if r[0] == "cmd"] == sorted(plan.commands)


def test_probe_plan_sticks_every_release_of_job_1():
    lines = gen_plan.probe_lines(1, iters=ITERS, budget=70)
    spins = [x.split() for x in lines if x.startswith("spin ")]
    assert [int(s[2]) for s in spins] == list(range(gen_plan.PROBE_RELEASES))
    assert {s[1] for s in spins} == {"1"}
    table = next(x.split()[1:] for x in lines if x.startswith("table "))
    assert table[9] == "70"


def test_truncated_log_is_recognised():
    log = flown(1)[1]
    assert cage.parse_log(log).end is None
    verdicts, _ = cage.evaluate(log, cage.draw(1, 2))
    assert set(verdicts.values()) == {"void"}


def check_plan_ranges(seed, level):
    """Every field of the plan inside SPEC section 4."""
    plan = cage.draw(seed, level)
    lines = gen_plan.plan_lines(plan, iters=ITERS, end_us=cage.RUN_US, step_us=cage.STEP_US)
    rows = [x.split() for x in lines[1:-1]]
    tables = [list(map(int, r[1:])) for r in rows if r[0] == "table"]
    assert 2 <= len(tables) <= 3, "one or two bad tables, then the good one"
    ids = plan.ids
    assert sorted(ids) == [0, 1, 2, 3]
    period, deadline, budget, emerg = (tables[-1][i:i + 4] for i in (0, 4, 8, 12))
    by = lambda xs: [xs[ids[r]] for r in range(4)]           # sensor, control, alarm, status
    ts, tc, ta, tst = (p // 2 for p in by(period))           # ms
    ds, dc, da, dst = (d / 2 for d in by(deadline))
    cs, cc, ca, cst = by(budget)
    assert tables[-1][16] == ids[cage.ALARM]
    assert ts in (20, 24, 28, 32) and ds == ts and 60 <= cs <= 140
    assert tc in (36, 40, 45, 48) and 0.5 * ts <= dc <= 0.85 * ts
    assert int(dc * 20 * 0.40) - 9 <= cc <= dc * 20 * 0.65 and (cc + cs) * cage.STEP_US > dc * 1000
    assert ta in (80, 90, 100, 120) and max(ds + 4, ta // 2) <= da <= 0.8 * ta and 80 <= ca <= 200
    assert tst in (200, 240, 300) and dst == 0.6 * tst and 160 <= cst <= 400
    assert by(emerg) == [2 * ts, 4 * tc, 2 * ta, 0]
    if level == 3:
        assert all(b % 10 == 0 for b in budget)
    for bad in tables[:-1]:
        diff = [(a, b) for a, b in zip(bad, tables[-1]) if a != b]
        assert len(diff) == 1 and diff[0][0] > diff[0][1]
    need = {int(r[1]): list(map(int, r[2:])) for r in rows if r[0] == "need"}
    less = 10 if level == 3 else 0
    for j in range(4):
        assert need[j][0] == budget[j] - less
        assert all(int(budget[j] * 0.7) <= x <= budget[j] - less for x in need[j])
    over = {(int(r[1]), int(r[2])): int(r[3]) for r in rows if r[0] == "over"}
    spin = {(int(r[1]), int(r[2])): int(r[3]) for r in rows if r[0] == "spin"}
    block = {(int(r[1]), int(r[2])): int(r[3]) for r in rows if r[0] == "block"}
    cmd = [(int(r[1]), int(r[2])) for r in rows if r[0] == "cmd"]
    window = next(r for r in rows if r[0] == "window")
    assert int(window[1]) in (3, 4) and int(window[2]) * cage.TICK_US in (200_000, 250_000, 300_000)
    assert bool(over) == (level == 2) and bool(spin) == (level == 3)
    assert bool(block) == bool(cmd) == (level >= 2)
    alarm = period[ids[cage.ALARM]] and deadline[ids[cage.ALARM]] * cage.TICK_US // cage.STEP_US
    for (j, n), steps in over.items():
        assert j == ids[cage.CONTROL] and alarm <= steps - budget[j] <= alarm * 13 // 10
    for (j, n), k in spin.items():
        assert j != ids[cage.ALARM] and 1 <= k < budget[j] - less
    for (j, n), dur in block.items():
        tick = period[j] * cage.TICK_US
        assert j == ids[cage.STATUS] and tick + 3000 <= dur < tick + 8000
    if level >= 2:
        assert [m for _, m in cmd] == [0, 1, 0] and len(block) == 2
        t_back, t_cmd, t_cmd_back = (t for t, _ in cmd)
        assert 11_500_000 <= t_cmd <= 12_500_000 and 2_000_000 <= t_cmd_back - t_cmd <= 3_000_000
        assert 0 < t_back < t_cmd < t_cmd_back < cage.RUN_US


@pytest.mark.parametrize("level", [1, 2, 3])
def test_thousand_plans_are_in_the_ranges_of_the_spec(level):
    for seed in range(1, 1001):
        check_plan_ranges(seed, level)
