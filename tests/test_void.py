"""A flown log with a line of the bench missing is void, with a line the firmware owes it is FAIL.

Every cut of the two flown logs is judged twice: by the log alone and as a run that its budget
stopped (judge.judge_run, rc=124). The second may fail run-completes and nothing else."""
import gzip
import json
import sys
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import gen_plan  # noqa: E402
import judge  # noqa: E402

DATA = Path(__file__).parent / "data"
LOGS = ("l1s1", "l2s1")


@lru_cache(maxsize=None)
def flown(stem):
    with gzip.open(DATA / f"{stem}-flown.bench.log.gz", "rt", encoding="ascii") as f:
        lines = tuple(f.read().splitlines())
    plan = gen_plan.from_json((DATA / f"{stem}.plan.json").read_text())
    return lines, plan, json.loads((DATA / f"{stem}.syms.json").read_text())


def kind(line):
    return line.split()[1]


def without(lines, i):
    return list(lines[:i] + lines[i + 1:])


def verdict(stem, lines):
    _, plan, syms = flown(stem)
    return judge.judge(lines, plan, syms)[:2]


@pytest.mark.parametrize("stem", LOGS)
def test_the_whole_log_passes(stem):
    lines = flown(stem)[0]
    assert lines[-1].endswith(" END")
    assert verdict(stem, list(lines)) == ("pass", ())


@pytest.mark.parametrize("stem", LOGS)
def test_cut_after_every_line_is_void(stem):
    lines = flown(stem)[0]
    wrong = [k for k in range(len(lines)) if verdict(stem, list(lines[:k])) != ("void", ())]
    assert wrong == []


@pytest.mark.parametrize("stem", LOGS)
def test_cut_after_every_line_of_a_run_the_budget_stopped(tmp_path, stem):
    lines, plan, syms = flown(stem)
    (tmp_path / "plan.json").write_text(gen_plan.to_json(plan))
    (tmp_path / "syms.json").write_text(json.dumps(syms))
    (tmp_path / "renode.log").write_text("")
    (tmp_path / "rc.txt").write_text("rc=124 limit_s=900\n")
    budget = void = 0
    stamp, booted = None, False
    with open(tmp_path / "bench.log", "w", encoding="ascii") as log:
        for k in range(len(lines)):                     # the file holds the first k lines
            got = judge.judge_run(tmp_path)[1][:2]
            # stopped before half of the plan, after the bench had booted and stamped
            if booted and stamp is not None and stamp < plan.end / 2:
                assert got == ("fail", ("run-completes",)), (k, got)
                budget += 1
            else:
                assert got == ("void", ()), (k, got)
                void += 1
            log.write(lines[k] + "\n")
            log.flush()
            booted = True
            if kind(lines[k]) == "STAMP":
                stamp = int(lines[k].split()[0])
    assert budget and void and budget + void == len(lines)
    print(f"{stem}: {len(lines)} cuts, {void} void, {budget} by the budget rule")


@pytest.mark.parametrize("stem", LOGS)
def test_a_missing_line_of_the_bench_is_void(stem):
    lines, plan, _ = flown(stem)
    counts = {}
    for i, line in enumerate(lines):
        if kind(line) in ("STAMP", "JOB", "MODEL", "END"):
            assert verdict(stem, without(lines, i)) == ("void", ()), line
            counts[kind(line)] = counts.get(kind(line), 0) + 1
    assert counts == {"MODEL": 1, "END": 1, "JOB": len(plan.jobs), "STAMP": plan.end // 100_000}


@pytest.mark.parametrize("stem", LOGS)
def test_a_missing_answer_is_a_fail(stem):
    lines, plan, _ = flown(stem)
    answers = [i for i, line in enumerate(lines) if kind(line) == "ANS"]
    assert len(answers) == len(plan.jobs)
    for i in answers:
        got, bad = verdict(stem, without(lines, i))
        assert got == "fail" and bad, (lines[i], got, bad)


@pytest.mark.parametrize("stem", LOGS)
def test_a_missing_heartbeat_is_a_fail(stem):
    """Every one but a last beat so close to END that the gap left stays within the limit."""
    lines, plan, _ = flown(stem)
    beats = [(i, int(line.split()[0])) for i, line in enumerate(lines) if kind(line) == "HEART"]
    times = [0] + [t for _, t in beats] + [plan.end]
    within = []
    for n, (i, t) in enumerate(beats):
        got = verdict(stem, without(lines, i))
        if times[n + 2] - times[n] > judge.parti.BEAT_LIMIT:
            assert got == ("fail", ("heartbeat",)), (lines[i], got)
        else:
            assert got == ("pass", ()), (lines[i], got)
            within.append(n)
    assert len(beats) > 600 and within in ([], [len(beats) - 1])
