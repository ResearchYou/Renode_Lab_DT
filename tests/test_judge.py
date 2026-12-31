"""judge.py on a committed excerpt of a flown log and on logs that are void, silent or switched."""
import gzip
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
sys.path.insert(0, str(Path.home() / "Renode_Lab_DT-factory/factory/plans/meterlink"))

import judge  # noqa: E402

DATA = Path(__file__).parent / "data"


def excerpt():
    with gzip.open(DATA / "l1s1-excerpt.reader.log.gz", "rt", encoding="ascii") as f:
        lines = f.read().splitlines()
    return lines, json.loads((DATA / "l1s1-excerpt.plan.json").read_text())


def test_flown_excerpt_passes():
    lines, plan = excerpt()
    result, meas, verdict = judge.judge(lines, plan)
    assert verdict == "pass", {c: w for c, w in result.items() if w}
    assert any(x.endswith(" STAMP") for x in lines) and lines[-1].endswith(" END")


def test_log_cut_before_its_end_line_is_void():
    lines, plan = excerpt()
    for cut in (lines[:-1], lines[: len(lines) // 2], []):
        result, meas, verdict = judge.judge(cut, plan)
        assert verdict == "void" and not result, cut[-1:] if cut else "empty"


def test_a_half_last_line_is_not_a_record(tmp_path):
    lines, plan = excerpt()
    p = tmp_path / "reader.log"
    p.write_text("\n".join(lines[:-1]) + "\n" + lines[-1][:5], encoding="ascii")
    assert judge.read_log(p) == lines[:-1]
    assert judge.judge(judge.read_log(p), plan)[2] == "void"


def test_silent_log_fails_every_check_but_run_completes():
    lines, plan = excerpt()
    silent = [x for x in lines if " RX " not in x]
    result, meas, verdict = judge.judge(silent, plan)
    assert verdict == "fail"
    assert judge.failed(result) == tuple(c for c in result if c != "run-completes")


def test_model_flight_reference_and_switch():
    plan = judge.link.draw(2, 1)
    log, result, meas, verdict = judge.model_row(plan, "reference")
    assert verdict == "pass"
    for name, check in (("stop_and_wait", "window-used"), ("rnr_as_rr", "not-ready"),
                        ("resend_oldest", "retransmit"), ("t1_50ms", "retransmit"),
                        ("idle_from_connect", "idle-end")):
        log, result, meas, verdict = judge.model_row(plan, name)
        assert verdict == "fail" and check in judge.failed(result), name


def test_long_answer_stopped_in_the_middle_names_the_unsent_s():
    plan = judge.link.draw(2, 1)
    for name in ("no_retransmit", "resend_newest"):
        log = judge.link.fly(plan, name)
        items, _ = judge.link.parse(log, plan)
        dropped = [(items[i - 1][3] >> 1) & 7 for i, it in enumerate(items)
                   if it[1] == "ev" and it[2] == "dropped"]
        assert dropped and dropped[0] == 3, (name, dropped)
        result, _, verdict = judge.judge(log, plan)
        raw, _, raw_verdict = judge.link.evaluate(log, plan)
        assert verdict == raw_verdict == "fail"
        assert {c for c, w in result.items() if w} == {c for c, w in raw.items() if w}
        for check in ("long", "retransmit"):
            assert result[check].startswith(raw[check])
            assert "N(S) 3 was lost and never sent again" in result[check], (name, check, result[check])
            assert "later reads fail with it" in result[check], (name, check, result[check])


def test_long_answer_whose_rest_was_never_sent_says_so():
    plan = judge.link.draw(2, 1)
    result, _, _ = judge.judge(judge.link.fly(plan, "idle_500ms"), plan)
    assert "the next one due, was never sent, and" in result["long"], result["long"]
    assert "again" not in result["long"]


@pytest.mark.parametrize("name", ["resend_oldest", "idle_from_connect"])
def test_no_missing_frame_is_named_when_it_did_arrive(name):
    """Both stop a long answer short although every due number reached the reader (seen in the model)."""
    short = 0
    for seed in range(1, 9):
        plan = judge.link.draw(2, seed)
        log = judge.link.fly(plan, name)
        result, _, _ = judge.judge(log, plan)
        raw, _, _ = judge.link.evaluate(log, plan)
        items, _ = judge.link.parse(log, plan)
        for check in ("long", "retransmit"):
            if raw.get(check) and result[check] != raw[check]:
                due = int(re.search(r"N\(S\) (\d)", result[check][len(raw[check]):]).group(1))
                at = int(raw["long"][2:].split(":")[0].split()[0])
                start = next(i for i, it in enumerate(items) if it[0] == at and it[1] == "step")
                end = next((i for i in range(start + 1, len(items)) if items[i][1] == "step"), len(items))
                arrived = {(it[3] >> 1) & 7 for i, it in enumerate(items[start:end], start)
                           if it[1] == "rx" and it[5] and not it[3] & 1
                           and items[i + 1:i + 2] != [(it[0], "ev", "dropped")]}
                assert due not in arrived, (name, seed, result[check])
        short += "short" in str(raw.get("long"))
    assert short, name


def test_wrong_long_answer_keeps_its_message():
    plan = judge.link.draw(2, 1)
    log = judge.link.fly(plan, "resend_wrong_data")
    result, _, verdict = judge.judge(log, plan)
    raw, _, _ = judge.link.evaluate(log, plan)
    assert verdict == "fail" and result["long"] == raw["long"]
    assert "never sent again" not in result["long"]


def test_judge_run_needs_marker_and_first_line(tmp_path):
    lines, plan = excerpt()
    d = tmp_path / "r"
    d.mkdir()
    (d / "plan.json").write_text(json.dumps(plan), encoding="ascii")
    (d / "reader.log").write_text("\n".join(lines) + "\n", encoding="ascii")
    (d / "renode.log").write_text("ML_PEER_FINISHED\n", encoding="ascii")
    assert judge.judge_run(d)[3] == "pass"
    (d / "renode.log").write_text("error CS0103\n", encoding="ascii")
    assert judge.judge_run(d)[3] == "void"
    (d / "renode.log").write_text("ML_PEER_FINISHED\n", encoding="ascii")
    (d / "reader.log").write_text("", encoding="ascii")
    assert judge.judge_run(d)[3] == "void"


VOID_CASES = [("cut", n) for n in range(1, 485)] + [("nofirst", 0), ("whole", 0), ("silent", 0)]


@pytest.mark.parametrize("kind,n", VOID_CASES)
def test_void_rules(kind, n):
    lines, plan = excerpt()
    assert len(lines) == 485
    if kind == "cut":
        result, meas, verdict = judge.judge(lines[:n], plan)
        assert verdict == "void" and not result, n
    elif kind == "nofirst":
        result, meas, verdict = judge.judge(lines[1:], plan)
        assert verdict == "void" and not result
    elif kind == "whole":
        result, meas, verdict = judge.judge(lines, plan)
        assert verdict == "pass", {c: w for c, w in result.items() if w}
    elif kind == "silent":
        silent = judge.link.fly(plan, "silent")
        result, meas, verdict = judge.judge(silent, plan)
        assert verdict == "fail"
        assert judge.failed(result) == tuple(c for c in result if c != "run-completes")