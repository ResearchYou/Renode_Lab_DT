"""judge.py: TCP reassembly, the host model's flights written as logs, and flown logs."""
import io
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
import gen_plan  # noqa: E402
import judge  # noqa: E402
from test_capture import with_sender  # noqa: E402

DATA = ROOT / "tests" / "data"


def bytes_of(pieces):
    assert [p[0] for p in pieces] == [sum(len(q[1]) for q in pieces[:i]) for i in range(len(pieces))]
    return b"".join(p[1] for p in pieces)


def test_reassembly_segment_twice():
    got = judge.reassemble([(0, b"abc", 10), (0, b"abc", 900), (3, b"de", 20)])
    assert got == [(0, b"abc", 10), (3, b"de", 20)]


def test_reassembly_out_of_order():
    got = judge.reassemble([(3, b"def", 10), (0, b"abc", 20)])
    assert got == [(0, b"abc", 20), (3, b"def", 10)]


def test_reassembly_partial_overlap_keeps_the_first_crossing():
    got = judge.reassemble([(0, b"abcd", 10), (2, b"cdef", 30)])
    assert got == [(0, b"abcd", 10), (4, b"ef", 30)]
    assert bytes_of(got) == b"abcdef"


def test_reassembly_stops_at_a_hole():
    assert bytes_of(judge.reassemble([(0, b"ab", 1), (5, b"fg", 2)])) == b"ab"


def flown(name):
    with tarfile.open(DATA / f"{name}.tar.xz") as tar:
        def read(member):
            return io.TextIOWrapper(tar.extractfile(member), encoding="ascii", errors="replace")
        return [read("plan.txt").read(), with_sender(read("frames.txt").readlines()), read("p.log").readlines()]


@pytest.mark.parametrize("level", (1, 2))
def test_model_reference_passes(level):
    result = judge.judge(*judge.model_logs(gen_plan.make(level, 1), "reference"))
    assert judge.failed(result) == []


@pytest.mark.parametrize("level", (1, 2))
def test_model_silent_fails_all_but_completion(level):
    result = judge.judge(*judge.model_logs(gen_plan.make(level, 1), "silent"))
    assert set(result["why"]) - set(judge.failed(result)) == {"run-completes"}


def test_model_stalled_client_takes_its_window():
    result = judge.judge(*judge.model_logs(gen_plan.make(2, 1), "reference"))
    assert result["measured"]["slow_bytes_after_stop"] == 4096


def test_flown_reference_passes():
    result = judge.judge(*flown("l1s1-reference"))
    assert "void" not in result, result
    assert judge.failed(result) == []


def test_flown_wrong_row_fails_as_flown():
    result = judge.judge(*flown("l1s1-mask_ignored"))
    assert "void" not in result, result
    assert judge.failed(result) == ["selection"]


def test_capture_cut_before_end_is_void():
    plan, frames, plog = flown("l1s1-reference")
    assert "capture was cut" in judge.judge(plan, frames[: len(frames) // 2], plog)["void"]
    assert "capture was cut" in judge.judge(plan, frames[:-1], plog)["void"]


def test_cut_p_log_and_dropped_lines_are_void():
    plan, frames, plog = flown("l1s1-reference")
    assert "no END" in judge.judge(plan, frames, plog[:-1])["void"]
    dropped = plog[:-1] + [plog[-1].replace("drops=0", "drops=3")]
    assert "dropped 3" in judge.judge(plan, frames, dropped)["void"]


def test_lost_sensor_frame_is_void():
    plan, frames, plog = flown("l1s1-reference")
    at = next(i for i, line in enumerate(frames) if " len=94 " in line)
    assert "sensor frames" in judge.judge(plan, frames[:at] + frames[at + 1:], plog)["void"]


def test_another_plan_file_is_void():
    plan, frames, plog = flown("l1s1-reference")
    assert "gate.draw" in judge.judge(plan.replace("seed 1", "seed 2"), frames, plog)["void"]
