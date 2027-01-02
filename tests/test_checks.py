"""checks.table and the wrapper around the judge on flown logs."""
import gzip
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
import checks  # noqa: E402
import judge  # noqa: E402

solar = judge.solar
DATA = ROOT / "tests" / "data"
ORDER = ("build", "host-tests", "trusted-inputs", "run-completes", "short-off", "battery-off",
         "no-retry", "restart", "harvest", "charge-voltage", "charge-held")


def pair(kind):
    out = []
    for p in ("A", "B"):
        with gzip.open(DATA / f"l1s1_{kind}{p}.log.gz", "rt", encoding="ascii") as f:
            out.append(re.sub(r"(?m)^\d+ (?=STAMP )", "", f.read()))
    return out


@pytest.mark.parametrize("level, count, total", ((1, 7, 13), (2, 9, 16)))
def test_table_ids_order_weights(level, count, total):
    rows = checks.table(level)
    ids = tuple(r["id"] for r in rows)
    assert tuple(checks.TABLE) == ORDER
    assert ids == checks.ids(level) == tuple(i for i in ORDER if i in ids)
    assert set(ids) == set(solar.CHECKS[level]) | set(checks.CONTRACT)
    assert len(ids) == count and sum(r["weight"] for r in rows) == total
    for r in rows:
        assert set(r) == {"id", "title", "group", "weight"} and r["title"]
        assert r["weight"] == solar.WEIGHTS[level].get(r["id"], 1)
        assert r["group"] in ("build", "functional", "robustness")


def test_no_third_level():
    with pytest.raises(ValueError):
        checks.ids(3)


def test_rows_of_the_flown_reference():
    rows, verdict, why = checks.rows(pair("ref"), solar.draw(1, 1))
    assert (verdict, why) == ("pass", "")
    assert [r["id"] for r in rows] == ["run-completes", "harvest", "charge-voltage",
                                       "charge-held"]
    assert all(r["ok"] and r["shown"] and r["detail"] == "passed" for r in rows)


class Recorder:
    def __init__(self):
        self.checked, self.unshown = {}, {}

    def check(self, id_, title, ok, **more):
        self.checked[id_] = (ok, more)

    def not_shown(self, id_, title, detail, **more):
        self.unshown[id_] = (detail, more)


def test_a_situation_that_never_came_up_is_not_shown_beside_a_failure():
    out = Recorder()
    verdict, why = checks.record(out, pair("silent"), solar.draw(1, 1))
    assert (verdict, why) == ("fail", "")
    assert set(out.checked) == {"harvest", "charge-held"}
    assert not any(ok for ok, _ in out.checked.values())
    assert set(out.unshown) == {"charge-voltage"}
    assert "never came to" in out.unshown["charge-voltage"][0]
    assert out.unshown["charge-voltage"][1] == {"group": "functional", "weight": 3}
    assert out.checked["harvest"][1]["weight"] == 4


def test_labkit_takes_the_rows():
    sys.path.insert(0, str(Path.home() / "Renode_Lab_DT-factory/factory/kit"))
    from labkit import Results

    results = Results("heliocharge", "HelioCharge")
    assert checks.record(results, pair("silent"), solar.draw(1, 1))[0] == "fail"


def test_a_void_run_has_no_rows():
    texts = pair("ref")
    assert checks.rows([texts[0]], solar.draw(1, 1)) == ([], "void", "a run is missing")
    rows, verdict, why = checks.rows([texts[0], texts[1][:1000]], solar.draw(1, 1))
    assert (rows, verdict) == ([], "void") and why
