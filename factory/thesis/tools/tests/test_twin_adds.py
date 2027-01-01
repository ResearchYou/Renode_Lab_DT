"""Tests of the table of what the emulated run adds: who refused a run, and that the committed table is current."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import twin_adds as ta  # noqa: E402


def checks(**passed):
    return [{"id": name.replace("_", "-") if name != "a_suite" else name, "passed": ok} for name, ok in passed.items()]


@pytest.mark.parametrize("found, who", [
    (checks(build=True, host_tests=True, answers=True), ""),
    (checks(build=False, host_tests=False, answers=False), "host"),
    (checks(build=True, native_tests=False, answers=False), "host"),
    (checks(build=True, a_suite=False, answers=False), "host"),
    (checks(build=True, host_tests=True, answers=False), "twin"),
    (checks(build=True, answers=False), "twin"),
])
def test_who_refused_a_run(found, who):
    assert ta.refused_by(found) == who


@pytest.fixture
def world(tmp_path):
    def session(persona, runs, mode="solve", local=()):
        name = f"im1-l2--{persona}--20270101T000000Z"
        doc = {"session_id": name, "image": "renode-lab/demo:im1-l2", "persona": {"id": persona, "mode": mode},
               "checks": [{"started": at, "exit_code": code} for at, code in local],
               "runs": [{"started": f"T{n}0", "passed": False, **extra} for n, (_, extra) in enumerate(runs, 1)]}
        record = tmp_path / "records/demo" / name
        record.mkdir(parents=True)
        (record / "summary.json").write_text(json.dumps(doc))
        for n, (found, _) in enumerate(runs, 1):
            if found is not None:
                out = tmp_path / "sessions" / name / f"private/runs/r{n:02d}/output/x"
                out.mkdir(parents=True)
                (out / "results.json").write_text(json.dumps({"passed": all(c["passed"] for c in found), "checks": found}))
    red, twin, good = (checks(build=True, host_tests=a, answers=b) for a, b in ((False, False), (True, False), (True, True)))
    session("ana", [(red, {}), (twin, {"void": True}), (twin, {}), (good, {})], local=[("T05", 1), ("T25", 0)])
    session("bob", [(None, {}), (good, {})])
    session("eve", [(twin, {})], mode="red-team")
    return tmp_path


def test_every_judged_run_gives_one_row_and_lost_ones_are_counted(world):
    text, gone = ta.collect(world / "records", world / "sessions")
    rows = [line.split(",") for line in text.splitlines()[1:]]
    assert gone == 1 and [(r[2].split("--")[1], r[3], r[4], r[6], r[7], r[8]) for r in rows] == [
        ("ana", "1", "0", "host", "red", "answers host-tests"), ("ana", "3", "0", "twin", "green", "answers"),
        ("ana", "4", "1", "", "green", ""), ("bob", "2", "1", "", "", "")]
    assert "| demo | 4 | 2 | 1 | 1 | 50 % | 1 |" in ta.table(text)


def test_the_document_holds_the_table_of_the_committed_data():
    assert ta.main(["--check"]) == 0


def test_a_document_without_the_marks_is_an_error(tmp_path):
    (tmp_path / "doc.md").write_text("nothing")
    with pytest.raises(SystemExit, match="is missing"):
        ta.main(["--doc", str(tmp_path / "doc.md")])
