"""checks.table and the wrapper around judge.judge on flown logs."""
import io
import sys
import tarfile
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import checks  # noqa: E402
import gen_plan  # noqa: E402
import judge  # noqa: E402
from test_capture import with_sender  # noqa: E402

gate = judge.gate
DATA = Path(__file__).parent / "data"
ORDER = ("build", "host-tests", "trusted-inputs", "run-completes", "framing", "selection",
         "complete", "bad-records", "latency", "reconnect", "loss-report", "catch-up",
         "silent", "full")


@lru_cache(maxsize=None)
def flown(name):
    with tarfile.open(DATA / f"{name}.tar.xz") as tar:
        def read(member):
            return io.TextIOWrapper(tar.extractfile(member), encoding="ascii",
                                    errors="replace")
        return read("plan.txt").read(), with_sender(read("frames.txt").readlines()), read("p.log").readlines()


def makes(name):
    return gen_plan.make(2 if name.startswith("l2") else 1, 1)


@pytest.mark.parametrize("level, total, count", ((1, 20, 10), (2, 32, 14)))
def test_table_ids_order_weights(level, total, count):
    rows = checks.table(level)
    ids = tuple(r["id"] for r in rows)
    assert tuple(checks.TABLE) == ORDER
    assert ids == checks.ids(level) == tuple(i for i in ORDER if i in ids)
    assert set(ids) == set(gate.CHECKS[level]) | {"build", "host-tests", "trusted-inputs"}
    assert len(ids) == count and sum(r["weight"] for r in rows) == total
    for r in rows:
        assert set(r) == {"id", "title", "group", "weight"} and r["title"]
        if r["id"] in gate.WEIGHTS[level]:
            assert r["weight"] == gate.WEIGHTS[level][r["id"]]
        else:
            assert r["weight"] == 1
        assert r["group"] in ("build", "functional", "robustness")


def test_no_third_level():
    with pytest.raises(ValueError):
        checks.ids(3)


def test_rows_of_a_passing_log():
    lines = flown("l1s1-reference")
    plan = makes("l1s1-reference")
    rows, verdict, why = checks.rows(lines, plan)
    assert (verdict, why) == ("pass", "")
    assert [r["id"] for r in rows] == [i for i in checks.ids(plan.level)
                                       if i in gate.CHECKS[plan.level]]
    assert all(r["ok"] and r["detail"] == "passed" for r in rows)


def test_rows_of_a_passing_level2_model_flight():
    lines = judge.model_logs(gen_plan.make(2, 1), "reference")
    plan = gen_plan.make(2, 1)
    rows, verdict, why = checks.rows(lines, plan)
    assert (verdict, why) == ("pass", "")
    assert [r["id"] for r in rows] == [i for i in checks.ids(2) if i in gate.CHECKS[2]]
    assert all(r["ok"] for r in rows)


def test_rows_of_a_failed_check_carry_the_validators_reason():
    lines = flown("l1s1-mask_ignored")
    plan = makes("l1s1-mask_ignored")
    rows, verdict, why = checks.rows(lines, plan)
    assert (verdict, why) == ("fail", "")
    want = judge.judge(*lines)["why"]
    bad = [r for r in rows if not r["ok"]]
    assert {r["id"] for r in bad} == {c for c, w in want.items() if w} == {"selection"}
    assert bad and all(r["detail"] == want[r["id"]] for r in bad)


def test_a_void_run_has_no_rows():
    plan_text, frames, plog = flown("l1s1-reference")
    rows, verdict, why = checks.rows((plan_text, frames[:50], plog), makes("l1s1-reference"))
    assert rows == [] and verdict == "void" and why


class Recorder:
    def __init__(self):
        self.rows = {}

    def check(self, id_, title, ok, **more):
        assert id_ not in self.rows
        self.rows[id_] = (title, ok, more)


def test_record_writes_rows_but_run_completes():
    lines = flown("l1s1-reference")
    plan = makes("l1s1-reference")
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
