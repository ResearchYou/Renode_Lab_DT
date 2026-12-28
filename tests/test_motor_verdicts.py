"""D2 (mt07): a failed check whose precondition failed says which precondition and when, and
the failed sets of every wrong firmware and never_sleeps at seeds 1 to 20 are the same as
before the text change (tests/data/mt07-before.tsv, written from motor.evaluate before it)."""
import gzip
from pathlib import Path

import pytest

from conftest import ROOT

import motor

DATA = Path(__file__).parent / "data"
BEFORE = DATA / "mt07-before.tsv"


def options(row):
    if row == "never_sleeps":
        return dict(motor.NOTHING["never_sleeps"])
    return dict(motor.WRONG[row][1])


def test_a_failed_precondition_names_the_condition_and_its_time():
    res = motor.evaluate(motor.simulate(2, 1, motor.NOTHING["never_sleeps"]),
                         motor.plan_text(2, 1), 2)
    reason = res["stop"][4]
    assert reason and "bridge was already off in the 100 ms before the stop command" in reason
    assert "at 6.692 s" in reason and "limit 20000 us" in reason
    stall = res["stall-trip"][4]
    assert stall and "not turning at half the command 1 ms before the jam at 4.829 s" in stall
    assert "limit 150000 us" in stall
    start = res["no-start"][4]
    assert start and "did not come on within 50 ms" in start and "at 0.279 s" in start


def test_a_failed_precondition_reaches_the_grader():
    import grade
    import judge
    plan = motor.plan_text(2, 1)
    lines = motor.log_text(motor.simulate(2, 1, motor.NOTHING["never_sleeps"]))
    end = motor.read_plan(plan)[1]
    lines = ["0 INIT", *lines, f"{end} END"]
    res, miss, verdict = judge.judge(lines, plan, 2)
    assert verdict == "fail"
    results = grade.Results("t", "t")
    grade.record_run(results, 1, res, 2)
    checks = {c["id"]: c for c in results._checks}
    assert "bridge was already off in the 100 ms before the stop command at 6.692 s" in \
        checks["stop"]["detail"]
    assert "not turning at half the command 1 ms before the jam at 4.829 s" in \
        checks["stall-trip"]["detail"]


def test_the_levelled_excerpt_failed_set_is_unchanged_by_the_text_change():
    with gzip.open(DATA / "l1s1-commands_read_every_100ms.motor.log.gz", "rt", encoding="ascii") as f:
        lines = f.read().splitlines()
    plan = (DATA / "l1s1-commands_read_every_100ms.plan.txt").read_text(encoding="ascii").splitlines()
    res = motor.evaluate(lines, plan, 1)
    assert {c for c, v in res.items() if not v[0]} == {"stop"}


def _check_row(item):
    row, level, seed, failed = item
    res = motor.evaluate(motor.simulate(level, seed, options(row)),
                         motor.plan_text(level, seed), level)
    got = ",".join(sorted(c for c, v in res.items() if not v[0]))
    return None if got == failed else (row, level, seed, got, failed)


def test_failed_sets_match_the_before_file():
    rows = []
    for line in BEFORE.read_text(encoding="ascii").splitlines()[1:]:
        row, level, seed, failed = line.split("\t")
        rows.append((row, int(level), int(seed), failed))
    assert len(rows) == 800
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(max_workers=1) as pool:
        out = list(pool.map(_check_row, rows, chunksize=8))
    assert [x for x in out if x] == []