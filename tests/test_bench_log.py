"""A flown run (tests/data: sw02-load3, seed 1, level 2, smoke firmware with a 60 ms
supervision) as the tree's parser, validator and judge read it."""
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted/tools"))
import judge  # noqa: E402
from judge import gen_plan, watch  # noqa: E402

DATA = Path(__file__).resolve().parent / "data"


@pytest.fixture(scope="module")
def flown():
    lines = (DATA / "bench.log").read_text().splitlines()
    plan = gen_plan.plan_from_text((DATA / "plan.txt").read_text())
    return lines, watch.dump_parse((DATA / "store.txt").read_text()), plan


def test_every_line_is_time_and_kind(flown):
    lines, dumps, plan = flown
    events = watch.parse(lines)
    assert len(events) == len(lines)
    assert [e[1] for e in events].count("BOOT") == len(plan["lives"]) == len(dumps)
    assert lines[0].startswith("0 MODEL stackwatch 1 level=2 k=4 w_us=")
    assert lines[-1].split()[1:] == ["END", f"lives={len(plan['lives'])}"]


def test_the_models_validator_judges_it(flown):
    verdict = watch.evaluate(*flown)
    assert "void" not in verdict
    for check in ("record-written", "record-content", "safe-state", "supervision", "run-completes"):
        assert verdict[check] == "pass", verdict[check]
    # the smoke firmware keeps one slot, so the ring check must fail: the dumps are really read
    assert verdict["ring-sequence"].startswith("fail")


@pytest.mark.parametrize("keep", [0.5, 0.99])
def test_a_truncated_log_is_void(flown, keep):
    lines, dumps, plan = flown
    assert "void" in watch.evaluate(lines[: int(len(lines) * keep)], dumps, plan)


def test_a_missing_dump_is_void(flown):
    lines, dumps, plan = flown
    assert watch.evaluate(lines, dumps[:-1], plan) == {"void": "store dumps missing"}


def copy_run(tmp_path):
    for name in ("bench.log", "store.txt", "plan.txt"):
        shutil.copy(DATA / name, tmp_path / name)
    return tmp_path


def test_the_judge_reads_a_run_directory(flown, tmp_path):
    got = judge.judge(copy_run(tmp_path))
    assert got == dict(watch.evaluate(*flown)) and judge.main([str(tmp_path)]) == 1


@pytest.mark.parametrize("name", ["bench.log", "store.txt", "plan.txt"])
def test_a_cut_file_is_void(tmp_path, name):
    run = copy_run(tmp_path)
    text = (run / name).read_text()
    (run / name).write_text(text[: len(text) // 2])
    assert all(r.startswith("void") for r in judge.judge(run).values())
    assert judge.main([str(run)]) == 3


@pytest.mark.parametrize("file,text", [("renode.log", "[ERROR] boom\n"), ("time.txt", "\tExit status: 124\n")])
def test_renode_not_ending_fails_run_completes(tmp_path, file, text):
    run = copy_run(tmp_path)
    (run / file).write_text(text)
    assert judge.judge(run)["run-completes"].startswith("fail")
