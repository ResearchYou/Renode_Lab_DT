"""judge.py on a committed excerpt of a flown log and on logs that are void, silent or switched."""
import gzip
import json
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