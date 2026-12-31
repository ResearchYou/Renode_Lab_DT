"""A flown log cut or with a trusted line missing is void; without a firmware answer it is FAIL."""
import gzip
import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import gen_plan  # noqa: E402
import judge  # noqa: E402

DATA = Path(__file__).parent / "data"
LOGS = ("l1s1-ref", "l2s1-ref")


@lru_cache(maxsize=None)
def flown(stem):
    level = 2 if stem.startswith("l2") else 1
    with gzip.open(DATA / f"{stem}.stage.log.gz", "rt", encoding="ascii") as f:
        lines = tuple(f.read().splitlines())
    plan = gen_plan.parse(gen_plan.text(judge.stage.draw(level, 1)))
    return lines, plan


def verdict(stem, lines):
    _, plan = flown(stem)
    _, _, v = judge.judge(list(lines), plan)
    return v


def kind(line):
    return line.split()[1]


def without(lines, i):
    return list(lines[:i] + lines[i + 1:])


@pytest.mark.parametrize("stem", LOGS)
def test_the_whole_log_passes(stem):
    lines, plan = flown(stem)
    assert lines[-1].endswith(" END")
    assert judge.judge(list(lines), plan)[2] == "pass"


@pytest.mark.parametrize("stem", LOGS)
def test_cut_after_every_200th_and_each_of_the_last_30_is_void(stem):
    lines = flown(stem)[0]
    cuts = sorted(set(range(200, len(lines), 200)) | set(range(len(lines) - 30, len(lines))))
    cuts = [k for k in cuts if 0 < k < len(lines)]
    wrong = [(k, verdict(stem, lines[:k])) for k in cuts if verdict(stem, lines[:k]) != "void"]
    assert wrong == []
    assert cuts
    print(f"{stem}: {len(cuts)} cuts, {len(cuts)} void")
    # missing trusted lines
    for k in ("MODEL", "STAMP", "END"):
        i = next(j for j, line in enumerate(lines) if kind(line) == k)
        assert verdict(stem, without(lines, i)) == "void", k
    i = next(j for j, line in enumerate(lines) if kind(line) == "REQ" and " i=0 " in line)
    assert verdict(stem, without(lines, i)) == "void", "REQ"
    # without one ANS it is a FAIL and not void
    answers = [i for i, line in enumerate(lines) if kind(line) == "ANS"]
    assert answers
    for i in (answers[0], answers[1], answers[len(answers) // 2], answers[-1]):  # l2: 0 is a home
        got = verdict(stem, without(lines, i))
        assert got == "fail", (lines[i], got)
