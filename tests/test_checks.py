"""checks.table and the wrapper around judge.judge on flown logs."""
import gzip
import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import checks  # noqa: E402
import judge  # noqa: E402

yard = judge.yard
DATA = Path(__file__).parent / "data"
ORDER = ("build", "host-tests", "trusted-inputs", "run-completes", "answers", "points", "aspect",
         "lock", "release", "grant", "safety", "debounce", "cancel")


@lru_cache(maxsize=None)
def flown(name):
    with gzip.open(DATA / f"{name}.log.gz", "rt", encoding="ascii") as f:
        lines = tuple(f.read().splitlines())
    return lines, yard.draw(2 if name.startswith("l2") else 1, 1)


@pytest.mark.parametrize("level, total, count", ((1, 24, 11), (2, 30, 13)))
def test_table_ids_order_weights(level, total, count):
    rows = checks.table(level)
    ids = tuple(r["id"] for r in rows)
    assert tuple(checks.TABLE) == ORDER
    assert ids == checks.ids(level) == tuple(i for i in ORDER if i in ids)
    assert set(ids) == set(yard.CHECKS[level]) | {"build", "host-tests", "trusted-inputs"}
    assert len(ids) == count and sum(r["weight"] for r in rows) == total
    for r in rows:
        assert set(r) == {"id", "title", "group", "weight"} and r["title"]
        assert r["weight"] == yard.WEIGHT[r["id"]]
        assert r["group"] in ("build", "functional", "robustness")


def test_no_third_level():
    with pytest.raises(ValueError):
        checks.ids(3)


@pytest.mark.parametrize("name", ("l1s1_reference", "l2s1_reference"))
def test_rows_of_a_passing_log(name):
    lines, plan = flown(name)
    rows, verdict, why = checks.rows(list(lines), plan)
    assert (verdict, why) == ("pass", "")
    assert [r["id"] for r in rows] == [i for i in checks.ids(plan.level)
                                       if i in yard.CHECKS[plan.level]]
    assert all(r["ok"] and r["detail"] == "passed" for r in rows)


@pytest.mark.parametrize("name", ("l1s1_no_point_stop", "l2s1_release_without_next"))
def test_rows_of_a_failed_check_carry_the_validators_reason(name):
    lines, plan = flown(name)
    rows, verdict, why = checks.rows(list(lines), plan)
    assert (verdict, why) == ("fail", "")
    want = judge.judge(list(lines), plan)[2]
    bad = [r for r in rows if not r["ok"]]
    assert {r["id"] for r in bad} == {c for c, w in want.items() if w}
    assert bad and all(r["detail"] == want[r["id"]] for r in bad)


def test_a_void_run_has_no_rows():
    lines, plan = flown("l1s1_reference")
    rows, verdict, why = checks.rows(list(lines[:50]), plan)
    assert rows == [] and verdict == "void" and why


class Recorder:
    def __init__(self):
        self.rows = {}

    def check(self, id_, title, ok, **more):
        assert id_ not in self.rows
        self.rows[id_] = (title, ok, more)


def test_record_writes_rows_but_run_completes():
    lines, plan = flown("l1s1_reference")
    out = Recorder()
    assert checks.record(out, list(lines), plan) == ("pass", "")
    rows = checks.rows(list(lines), plan)[0]
    assert list(out.rows) == [r["id"] for r in rows if r["id"] != "run-completes"]
    for r in rows:
        if r["id"] in out.rows:
            title, ok, more = out.rows[r["id"]]
            group, weight, want = checks.TABLE[r["id"]]
            assert (title, ok, more) == (want, r["ok"],
                                         {"group": group, "weight": weight, "detail": r["detail"]})
