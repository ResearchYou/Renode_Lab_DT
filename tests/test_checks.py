"""checks.table and the wrapper around judge.judge on flown logs."""
import gzip
import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import checks  # noqa: E402
import gen_plan  # noqa: E402
import judge  # noqa: E402

DATA = Path(__file__).parent / "data"
ORDER = checks.TABLE


@lru_cache(maxsize=None)
def flown(name):
    level = 2 if name.startswith("l2") else 1
    with gzip.open(DATA / f"{name}.stage.log.gz", "rt", encoding="ascii") as f:
        lines = f.read().splitlines()
    plan = gen_plan.parse(gen_plan.text(judge.stage.draw(level, 1)))
    return lines, plan


@pytest.mark.parametrize("level, total, count", ((1, 23, 12), (2, 35, 16)))
def test_table_ids_order_weights(level, total, count):
    rows = checks.table(level)
    ids = tuple(r["id"] for r in rows)
    assert ids == checks.ids(level) == tuple(i for i in ORDER if i in ids)
    assert set(ids) == set(judge.stage.CHECKS[level]) | {"build", "host-tests", "trusted-inputs"}
    assert len(ids) == count and sum(r["weight"] for r in rows) == total
    for r in rows:
        assert set(r) == {"id", "title", "group", "weight"} and r["title"]
        assert r["weight"] == judge.stage.WEIGHT[r["id"]]
        assert r["group"] in ("build", "functional", "robustness")


def test_no_third_level():
    with pytest.raises(ValueError):
        checks.ids(3)


@pytest.mark.parametrize("name", ("l1s1-ref", "l2s1-ref"))
def test_rows_of_a_passing_log(name):
    lines, plan = flown(name)
    rows, verdict, why = checks.rows(lines, plan)
    assert (verdict, why) == ("pass", "")
    assert [r["id"] for r in rows] == [i for i in checks.ids(plan.level)
                                       if i in judge.stage.CHECKS[plan.level]]
    assert all(r["ok"] and r["detail"] == "passed" for r in rows)


def test_rows_of_a_failed_check_carry_the_validators_reason():
    lines, plan = flown("l1s1-ref")
    bad_lines = list(lines)
    i = next(k for k, x in enumerate(bad_lines) if " ANS " in x)
    bad_lines[i] = bad_lines[i].replace("st=done", "st=full")
    rows, verdict, why = checks.rows(bad_lines, plan)
    assert (verdict, why) == ("fail", "")
    why2, _, _ = judge.judge(bad_lines, plan)
    bad = [r for r in rows if not r["ok"]]
    assert "answers" in [r["id"] for r in bad]
    for r in bad:
        assert r["detail"] == why2[r["id"]]


def test_a_void_run_has_no_rows():
    lines, plan = flown("l1s1-ref")
    rows, verdict, why = checks.rows(lines[:50], plan)
    assert rows == [] and verdict == "void" and why


class Recorder:
    def __init__(self):
        self.rows = {}

    def check(self, id_, title, ok, **more):
        assert id_ not in self.rows
        self.rows[id_] = (title, ok, more)


def test_record_writes_rows_but_run_completes():
    lines, plan = flown("l1s1-ref")
    out = Recorder()
    assert checks.record(out, lines, plan) == ("pass", "")
    rows = checks.rows(lines, plan)[0]
    assert list(out.rows) == [r["id"] for r in rows if r["id"] != "run-completes"]
    for r in rows:
        if r["id"] in out.rows:
            title, ok, more = out.rows[r["id"]]
            group, weight, want = checks.TABLE[r["id"]]
            assert (title, ok, more) == (want, r["ok"],
                                         {"group": group, "weight": weight, "detail": r["detail"]})
