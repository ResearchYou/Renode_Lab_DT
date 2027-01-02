"""A cut or holed log judges nothing: the flown reference of tests/data, cut after every 50th
line and at each of its last 30 lines, and with single lines taken out.

Four answers are not void.  They come from trusted/model/solar.py's evaluate (not to be
changed here) and judge.py's single-log path; each is pinned below and marked FINDING."""
import gzip
import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
import checks  # noqa: E402
import judge  # noqa: E402

DATA = ROOT / "tests" / "data"
SETS = {"L1": (1, ("l1s1_refA", "l1s1_refB")), "L2-S": (2, ("l2s1_refS",))}


@lru_cache(maxsize=None)
def flown(name):
    with gzip.open(DATA / f"{name}.log.gz", "rt", encoding="ascii") as f:
        return tuple(f.read().splitlines(keepends=True))


@lru_cache(maxsize=None)
def plan(level):
    return judge.solar.draw(level, 1)


def verdict(level, logs):
    return judge.judge_logs_text(["".join(x) for x in logs], plan(level))[:2]


def changed(name, change):
    """The set with run number `i` replaced by change(lines), for every i."""
    level, names = SETS[name]
    for i in range(len(names)):
        yield level, [change(flown(n)) if j == i else flown(n) for j, n in enumerate(names)]


@pytest.mark.parametrize("name", SETS)
def test_the_whole_logs_pass(name):
    level, names = SETS[name]
    assert verdict(level, [flown(n) for n in names]) == ("pass", ())


@pytest.mark.parametrize("name", SETS)
def test_every_cut_is_void(name):
    level, names = SETS[name]
    cuts = 0
    for i, n in enumerate(names):
        total = len(flown(n))
        at = sorted(set(range(50, total, 50)) | set(range(total - 30, total)))
        for k in at:
            logs = [flown(x)[:k] if j == i else flown(x) for j, x in enumerate(names)]
            assert verdict(level, logs)[0] == "void", (n, k)
            cuts += 1
    print(f"{name}: {cuts} cuts, all void")


def without(kind, index=0):
    def change(lines):
        hits = [k for k, x in enumerate(lines) if x.split()[:1] == [kind]]
        k = hits[index]
        return lines[:k] + lines[k + 1:]
    return change


@pytest.mark.parametrize("name", SETS)
@pytest.mark.parametrize("kind", ("MODEL", "END"))
def test_without_the_model_or_end_line_is_void(name, kind):
    for level, logs in changed(name, without(kind)):
        assert verdict(level, logs)[0] == "void"


def test_without_the_model_line_of_each_run_is_void_even_if_the_other_is_whole():
    a, b = flown("l1s1_refA"), flown("l1s1_refB")
    assert verdict(1, [a, without("MODEL")(b)])[0] == "void"


@pytest.mark.parametrize("name", SETS)
def test_without_one_stamp(name):
    # FINDING: evaluate asks for RUN_MS // 100 - 1 = 299 of the 300 STAMP lines
    for level, logs in changed(name, without("STAMP", 100)):
        assert verdict(level, logs) == ("pass", ())
    for level, logs in changed(name, lambda x: without("STAMP", 5)(without("STAMP", 100)(x))):
        assert verdict(level, logs)[0] == "void"


@pytest.mark.parametrize("name", SETS)
def test_without_one_bin(name):
    # FINDING: a log with a hole is a FAIL of run-completes, not void
    for level, logs in changed(name, without("BIN", 1000)):
        v, bad = verdict(level, logs)
        assert v == "fail" and "run-completes" in bad, (v, bad)


def test_without_one_ev():
    # FINDING: evaluate takes the fault's times from the plan and never reads EV lines
    for level, logs in changed("L2-S", without("EV")):
        assert verdict(level, logs) == ("pass", ())


def test_one_run_of_two_missing():
    # FINDING: judge.py judges a single log on its own run; the check table does not
    a = flown("l1s1_refA")
    assert verdict(1, [a]) == ("pass", ())
    for texts in (["".join(a)], []):
        assert checks.rows(texts, plan(1)) == ([], "void", "a run is missing")
    assert verdict(1, [a, a])[0] == "void"
