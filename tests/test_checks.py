"""checks.table and the wrapper around judge.judge_run on flown logs."""
import gzip
import lzma
import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import checks  # noqa: E402
import gen_plan  # noqa: E402
import judge  # noqa: E402

cargo = gen_plan.cargo
DATA = Path(__file__).parent / "data"
ORDER = ("build", "host-tests", "trusted-inputs", "run-completes", "answers", "stored",
         "program-once", "marks", "durable", "torn", "correct", "image", "retire", "double",
         "erases", "answer-time")


@lru_cache(maxsize=None)
def flown(name):
    if name == "plain":
        with gzip.open(DATA / "plain.log.gz", "rt", encoding="ascii") as f:
            lines = f.read().splitlines()
        image = gzip.decompress((DATA / "plain.image.gz").read_bytes())
        plan = cargo.draw(1, 1)
    elif name == "no_correct":
        with gzip.open(DATA / "no_correct.log.gz", "rt", encoding="ascii") as f:
            lines = f.read().splitlines()
        image = gzip.decompress((DATA / "no_correct.image.gz").read_bytes())
        plan = cargo.draw(1, 1)
    elif name == "plain2":
        with lzma.open(DATA / "plain2.log.xz", "rt", encoding="ascii") as f:
            lines = f.read().splitlines()
        plan = cargo.draw(2, 1)
        image = judge.twin(plan, "reference")[1]
    else:
        raise KeyError(name)
    return lines, image, plan


def run_dir(tmp_path, name, lines=None, image=None):
    stored, stored_image, plan = flown(name)
    (tmp_path / "plan.txt").write_text(gen_plan.text(plan), encoding="ascii")
    (tmp_path / "cargo.log").write_text("\n".join(stored if lines is None else lines) + "\n",
                                        encoding="ascii")
    (tmp_path / "image.bin").write_bytes(stored_image if image is None else image)
    return tmp_path


@pytest.mark.parametrize("level, total, count", ((1, 24, 12), (2, 33, 16)))
def test_table_ids_order_weights(level, total, count):
    rows = checks.table(level)
    ids = tuple(r["id"] for r in rows)
    assert ids == checks.ids(level) == tuple(i for i in ORDER if i in ids)
    assert set(ids) == set(cargo.CHECKS[level]) | {"build", "host-tests", "trusted-inputs"}
    assert len(ids) == count and sum(r["weight"] for r in rows) == total
    for r in rows:
        assert set(r) == {"id", "title", "group", "weight"} and r["title"]
        assert r["weight"] == cargo.WEIGHT[r["id"]]
        assert r["group"] in ("build", "functional", "robustness")
    assert set(checks.TABLE) == set(cargo.WEIGHT)


def test_no_third_level():
    with pytest.raises(ValueError):
        checks.ids(3)


@pytest.mark.parametrize("name", ("plain", "plain2"))
def test_rows_of_a_passing_log(tmp_path, name):
    d = run_dir(tmp_path, name)
    rows, verdict, why = checks.rows(d)
    plan = flown(name)[2]
    assert (verdict, why) == ("pass", "")
    assert [r["id"] for r in rows] == [i for i in checks.ids(plan.level)
                                       if i in cargo.CHECKS[plan.level]]
    assert all(r["ok"] and r["detail"] == "passed" for r in rows)


def test_rows_of_a_failed_check_carry_the_validators_reason(tmp_path):
    d = run_dir(tmp_path, "no_correct")
    rows, verdict, why = checks.rows(d)
    assert (verdict, why) == ("fail", "")
    bad = [r for r in rows if not r["ok"]]
    assert [r["id"] for r in bad] == ["durable", "correct"]
    first = judge.judge_run(d)[3]
    for r in bad:
        assert r["detail"] == first[r["id"]] != "passed"


def test_rows_of_a_failed_level_2_check_carry_the_reason(tmp_path):
    lines, _, _ = flown("plain2")
    lines = [x.replace("st=done", "st=full", 1) if " ANS " in x and "st=done" in x else x
             for x in lines]
    lines = [x.replace("st=done", "st=full", 1) if " ANS " in x and "st=done" in x else x
             for x in lines]
    d = run_dir(tmp_path, "plain2", lines=lines)
    rows, verdict, why = checks.rows(d)
    assert (verdict, why) == ("fail", "")
    first = judge.judge_run(d)[3]
    bad = [r for r in rows if not r["ok"]]
    assert bad and all(r["detail"] == first[r["id"]] for r in bad)


def test_a_void_run_has_no_rows(tmp_path):
    d = run_dir(tmp_path, "plain2", lines=flown("plain2")[0][:100])
    rows, verdict, why = checks.rows(d)
    assert rows == [] and verdict == "void" and why


class Recorder:
    def __init__(self):
        self.rows = {}

    def check(self, id_, title, ok, **more):
        assert id_ not in self.rows
        self.rows[id_] = (title, ok, more)


@pytest.mark.parametrize("name, verdict", (("plain", "pass"), ("no_correct", "fail")))
def test_record_writes_the_rows_but_run_completes(tmp_path, name, verdict):
    d = run_dir(tmp_path, name)
    out = Recorder()
    assert checks.record(out, d) == (verdict, "")
    rows = checks.rows(d)[0]
    assert list(out.rows) == [r["id"] for r in rows if r["id"] != "run-completes"]
    for r in rows:
        if r["id"] in out.rows:
            title, ok, more = out.rows[r["id"]]
            group, weight, want = checks.TABLE[r["id"]]
            assert (title, ok, more) == (want, r["ok"],
                                         {"group": group, "weight": weight, "detail": r["detail"]})


def test_record_of_a_void_log_writes_nothing(tmp_path):
    d = run_dir(tmp_path, "plain2", lines=flown("plain2")[0][1:])
    out = Recorder()
    verdict, why = checks.record(out, d)
    assert verdict == "void" and why and out.rows == {}
