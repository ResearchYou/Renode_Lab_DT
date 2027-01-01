"""A flown log cut, or with a trusted line missing, is void; without a firmware answer it is FAIL."""
import gzip
import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import judge  # noqa: E402

yard = judge.yard
DATA = Path(__file__).parent / "data"
REFERENCES = ("l1s1_reference", "l2s1_reference")
WRONG = ("l1s1_no_point_stop", "l2s1_release_without_next")


@lru_cache(maxsize=None)
def flown(name):
    with gzip.open(DATA / f"{name}.log.gz", "rt", encoding="ascii") as f:
        lines = tuple(f.read().splitlines())
    return lines, yard.draw(2 if name.startswith("l2") else 1, 1)


def verdict(name, lines):
    return judge.judge(list(lines), flown(name)[1])[0]


def kind(line):
    return line.split()[1]


def without(lines, i):
    return lines[:i] + lines[i + 1:]


def cuts_of(lines):
    """Lengths kept: after every 200th line and at each of the last 30 lines."""
    n = len(lines)
    return sorted(k for k in set(range(200, n, 200)) | set(range(n - 30, n)) if 0 < k < n)


@pytest.mark.parametrize("name", REFERENCES)
def test_the_whole_log_passes(name):
    lines = flown(name)[0]
    assert kind(lines[-1]) == "END"
    assert verdict(name, lines) == "pass"


@pytest.mark.parametrize("name", REFERENCES)
def test_a_cut_reference_is_void(name):
    lines = flown(name)[0]
    cuts = cuts_of(lines)
    got = {k: verdict(name, lines[:k]) for k in cuts}
    assert cuts and [k for k in cuts if got[k] != "void"] == []
    print(f"{name}: {len(lines)} lines, {len(cuts)} cuts, {len(cuts)} void")


@pytest.mark.parametrize("name", WRONG)
def test_a_wrong_row_cut_in_its_middle_is_void(name):
    lines = flown(name)[0]
    assert verdict(name, lines) == "fail"
    head = lines[:len(lines) // 2]
    proven = any(kind(x) in ("ACCIDENT", "GIVEUP") for x in head)
    got = verdict(name, head)
    assert got in (("void", "fail") if proven else ("void",))
    print(f"{name}: cut at {len(head)} of {len(lines)}, accident or GIVEUP before: {proven}, {got}")


@pytest.mark.parametrize("name", REFERENCES)
@pytest.mark.parametrize("word", ("MODEL", "STAMP", "END", "REQ"))
def test_without_one_trusted_line_is_void(name, word):
    lines = flown(name)[0]
    found = [i for i, line in enumerate(lines) if kind(line) == word]
    assert found
    if word == "STAMP":
        found = [found[0], found[len(found) // 2], found[-1]]
    for i in found:  # every MODEL, END and REQ line, one at a time
        assert verdict(name, without(lines, i)) == "void", lines[i]


@pytest.mark.parametrize("name", REFERENCES)
def test_without_one_answer_is_fail_not_void(name):
    lines = flown(name)[0]
    answers = [i for i, line in enumerate(lines) if kind(line) == "ANS"]
    assert answers and any(lines[i].endswith("st=failed") for i in answers)
    for i in answers:
        assert verdict(name, without(lines, i)) == "fail", lines[i]
