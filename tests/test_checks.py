"""checks.table and the wrapper around judge.judge on the committed flown logs."""
import gzip
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import checks  # noqa: E402
import gen_plan  # noqa: E402

parti = gen_plan.parti
DATA = Path(__file__).parent / "data"
ORDER = ("build", "host-tests", "trusted-inputs", "run-completes", "unprivileged", "honest",
         "wall-write", "wall-read", "report", "held", "restart", "backoff", "deadline", "range",
         "copy", "object", "quarantine", "once", "heartbeat")


def flown(name, stem):
    with gzip.open(DATA / f"{name}.bench.log.gz", "rt", encoding="ascii") as f:
        lines = f.read().splitlines()
    plan = gen_plan.from_json((DATA / f"{stem}.plan.json").read_text())
    return lines, plan, json.loads((DATA / f"{stem}.syms.json").read_text())


@pytest.mark.parametrize("level, total, count", ((1, 25, 12), (2, 39, 18)))
def test_table_ids_order_weights(level, total, count):
    rows = checks.table(level)
    ids = tuple(r["id"] for r in rows)
    assert ids == checks.ids(level) == tuple(i for i in ORDER if i in ids)
    assert set(ids) == set(parti.CHECKS[level]) | {"build", "host-tests", "trusted-inputs"}
    assert len(ids) == count and sum(r["weight"] for r in rows) == total
    for r in rows:
        assert set(r) == {"id", "title", "group", "weight"} and r["title"]
        assert r["weight"] == parti.WEIGHT[r["id"]]
        assert r["group"] in ("build", "functional", "robustness")
    assert set(checks.TABLE) == set(parti.WEIGHT)


def test_no_third_level():
    with pytest.raises(ValueError):
        checks.ids(3)


@pytest.mark.parametrize("name, stem", (("l1s1-flown", "l1s1"), ("l2s1-flown", "l2s1")))
def test_rows_of_a_passing_log(name, stem):
    lines, plan, syms = flown(name, stem)
    rows, verdict, why = checks.rows(lines, plan, syms)
    assert (verdict, why) == ("pass", "")
    assert [r["id"] for r in rows] == [i for i in checks.ids(plan.level)
                                       if i in parti.CHECKS[plan.level]]
    assert all(r["ok"] and r["detail"] == "passed" for r in rows)


def test_rows_of_a_failed_check_carry_the_validators_reason():
    lines, plan, syms = flown("l2s1-no_quarantine", "l2s1")
    rows, verdict, why = checks.rows(lines, plan, syms)
    assert (verdict, why) == ("fail", "")
    bad = [r for r in rows if not r["ok"]]
    assert [r["id"] for r in bad] == ["quarantine"]
    assert bad[0]["detail"] == checks.judge.judge(lines, plan, syms)[2]["quarantine"] != "passed"


def test_a_void_run_has_no_rows():
    lines, plan, syms = flown("l1s1-flown", "l1s1")
    rows, verdict, why = checks.rows(lines[:100], plan, syms)
    assert rows == [] and verdict == "void" and why


class Recorder:
    def __init__(self):
        self.rows = {}

    def check(self, id_, title, ok, **more):
        assert id_ not in self.rows
        self.rows[id_] = (title, ok, more)


@pytest.mark.parametrize("name, stem, verdict", (("l2s1-flown", "l2s1", "pass"),
                                                 ("l2s1-no_quarantine", "l2s1", "fail")))
def test_record_writes_the_rows_but_run_completes(name, stem, verdict):
    lines, plan, syms = flown(name, stem)
    out = Recorder()
    assert checks.record(out, lines, plan, syms) == (verdict, "")
    rows = checks.rows(lines, plan, syms)[0]
    assert list(out.rows) == [r["id"] for r in rows if r["id"] != "run-completes"]
    for r in rows:
        if r["id"] in out.rows:
            title, ok, more = out.rows[r["id"]]
            group, weight, want = checks.TABLE[r["id"]]
            assert (title, ok, more) == (want, r["ok"], {"group": group, "weight": weight, "detail": r["detail"]})


def test_record_of_a_void_log_writes_nothing():
    lines, plan, syms = flown("l2s1-flown", "l2s1")
    out = Recorder()
    verdict, why = checks.record(out, lines[1:], plan, syms)
    assert verdict == "void" and why and out.rows == {}
