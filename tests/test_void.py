"""A flown log with a line of the bench missing is void; with a line the firmware owes it is FAIL.

The level 1 log is tests/data/plain (cl02-p4). The level 2 log is tests/data/plain2.log.xz
(cl03-p2, plain2-s1, seed 1); its 64 KiB image is not stored (its compressed size would break the
data budget) and is regenerated with judge.twin for the same plan and bench data.
"""
import gzip
import lzma
import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import gen_plan  # noqa: E402
import judge  # noqa: E402

cargo = gen_plan.cargo
DATA = Path(__file__).parent / "data"
LOGS = ("plain", "plain2")


@lru_cache(maxsize=None)
def flown(stem):
    if stem == "plain":
        with gzip.open(DATA / "plain.log.gz", "rt", encoding="ascii") as f:
            lines = tuple(f.read().splitlines())
        image = gzip.decompress((DATA / "plain.image.gz").read_bytes())
        plan = cargo.draw(1, 1)
    else:
        with lzma.open(DATA / "plain2.log.xz", "rt", encoding="ascii") as f:
            lines = tuple(f.read().splitlines())
        plan = cargo.draw(2, 1)
        image = judge.twin(plan, "reference")[1]
    return lines, image, plan


def verdict(stem, lines, image=None):
    _, img, plan = flown(stem)
    v, bad, _ = judge.evaluate(lines, img if image is None else image, plan)
    return v, bad


def kind(line):
    return line.split()[1]


def without(lines, i):
    return list(lines[:i] + lines[i + 1:])


@pytest.mark.parametrize("stem", LOGS)
def test_the_whole_log_passes(stem):
    lines, image, plan = flown(stem)
    assert lines[-1].endswith(" END")
    assert verdict(stem, list(lines)) == ("pass", ())


@pytest.mark.parametrize("stem", LOGS)
def test_cut_after_every_20th_and_each_of_the_last_50_lines_is_void(stem):
    lines = flown(stem)[0]
    cuts = sorted(set(range(20, len(lines), 20)) | set(range(len(lines) - 50, len(lines))))
    wrong = [(k, verdict(stem, list(lines[:k]))) for k in cuts
             if verdict(stem, list(lines[:k])) != ("void", ())]
    assert wrong == []
    assert cuts
    print(f"{stem}: {len(cuts)} cuts, {len(cuts)} void")


@pytest.mark.parametrize("stem", LOGS)
def test_a_missing_stamp_req_model_or_end_is_void(stem):
    lines = flown(stem)[0]
    for k in ("STAMP", "MODEL", "END"):
        i = next(j for j, line in enumerate(lines) if kind(line) == k)
        assert verdict(stem, without(lines, i)) == ("void", ()), k
    i = next(j for j, line in enumerate(lines)
             if kind(line) == "REQ" and " i=0 " in line)
    assert verdict(stem, without(lines, i)) == ("void", ()), "REQ"
    # without the image
    assert verdict(stem, list(lines), b"") == ("void", ())


@pytest.mark.parametrize("stem", LOGS)
def test_a_missing_answer_is_a_fail(stem):
    lines = flown(stem)[0]
    answers = [i for i, line in enumerate(lines) if kind(line) == "ANS"]
    assert answers
    for i in (answers[0], answers[len(answers) // 2], answers[-1]):
        got, bad = verdict(stem, without(lines, i))
        assert got == "fail" and bad, (lines[i], got, bad)
