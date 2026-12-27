"""The trusted side of TimeCage against small excerpts of flown logs (tests/data).

cage.py is imported from the factory hub (TC_HUB), never copied.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(__file__).resolve().parent / "data"
sys.path.insert(0, str(ROOT / "trusted/tools"))
import chain  # noqa: E402
import gen_plan  # noqa: E402

cage = gen_plan.load_cage()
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
        assert x == chain.token(chain.key_of(seed), j, n, k)
        assert answer == chain.mix(x, ITERS)
    steps = [tuple(map(int, line.split()[2:])) for line in log if line.split()[1] == "S"]
    assert steps[: len(tokens)] == [t[:3] for t in tokens]


def test_another_key_gives_another_chain():
    j, n, k, x, _ = flown(1)[0][0]
    assert x != chain.token(chain.key_of(2), j, n, k)


@pytest.mark.parametrize("level", [1, 2])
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
