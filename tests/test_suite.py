"""The grader's host-suite cases: every expectation agrees with the model, what is enumerated,
what is drawn anew, and the lines of results.json."""
import random
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted" / "model"), str(ROOT / "trusted" / "native"),
                str(Path.home() / "Renode_Lab_DT-factory/factory/kit")]

import gate  # noqa: E402
import suite  # noqa: E402
from labkit import hostjudge  # noqa: E402

LEVELS = (1, 2)
DRAWN = ("crc-drawn-", "parser_frames-", "parser_two-", "filter_first-", "filter_repeat-")


def of(cases, call):
    return [c for c in cases if c.call == call]


def agrees(case, value):
    return case.expect((value,)) if callable(case.expect) else value == case.expect


@pytest.mark.parametrize("level", LEVELS)
def test_crc_and_datagram_cases_are_the_judged_corners(level):
    cases = suite.cases(random.Random(1), level)
    assert len({c.id for c in cases}) == len(cases)
    crc = of(cases, "crc")
    fixed = {c.args[0] for c in crc if c.id.startswith("crc-fixed")}
    assert {b"123456789", b"", b"\x00", bytes(range(44)), bytes(range(48))} <= fixed
    assert len([c for c in crc if c.id.startswith("crc-drawn")]) == 50
    for c in crc:
        assert agrees(c, gate.crc32_ieee(c.args[0]))
    dg = of(cases, "check")
    lens = [c for c in dg if c.id.startswith("dgram_length-")]
    assert sorted(int(c.id.rsplit("-", 1)[1]) for c in lens) == list(range(65))
    for c in lens:
        assert c.expect == (int(gate.check_datagram(c.args[0])), 0)
    bits = [c for c in dg if c.id.startswith("dgram_bits-")]
    assert len(bits) == 385 and sum("control" in c.id for c in bits) == 1
    for c in bits:
        assert c.expect == (int(gate.check_datagram(c.args[0])), 0)
    header = [c for c in dg if c.id.startswith("dgram_header-")]
    assert {c.id.split("-", 1)[1] for c in header} >= {
        "good", "magic-swapped", "version-2", "source-0", "source-5", "source-255"}
    for c in header:
        assert c.expect == (int(gate.check_datagram(c.args[0])), 0), c.id
    outs = of(cases, "check_out")
    assert outs and all(c.expect[0] == 1 and c.expect[4] == 0 for c in outs)
    assert any(c.expect[2] == 0x01020304 for c in outs)


@pytest.mark.parametrize("level", LEVELS)
def test_parser_cases_are_drawn_streams_and_two_parsers(level):
    cases = suite.cases(random.Random(2), level)
    whole = [c for c in of(cases, "parser_whole") if c.id.startswith("parser_frames-whole-")]
    assert len(whole) == 20
    bytes_ = [c for c in of(cases, "parser_bytes")
              if c.id.startswith("parser_frames-bytes-")]
    chunks = [c for c in of(cases, "parser_chunks")
              if c.id.startswith("parser_frames-chunks-")]
    assert len(bytes_) == 20 and len(chunks) == 20
    for w, b, k in zip(whole, bytes_, chunks):
        stream = w.args[1]
        assert b.args[1] == stream
        assert b"".join(k.args[1:]) == stream
        parser = gate.StreamParser()
        frames = parser.feed(stream)
        want = b"".join(bytes((ft, body[0] if ft == gate.TYPE_HELLO else 0))
                        for ft, body, _ in frames)
        assert w.expect == (want, 0) and b.expect == (want, 0) and k.expect == (want, 0)
        kinds = [ft for ft, _, _ in frames]
        assert gate.TYPE_HELLO in kinds and gate.TYPE_PING in kinds
    two = of(cases, "parser_two")
    assert len(two) == 20
    for c in two:
        for stream in c.args:
            parser = gate.StreamParser()
            frames = parser.feed(stream)
            kinds = [ft for ft, _, _ in frames]
            assert gate.TYPE_HELLO in kinds and gate.TYPE_PING in kinds
        assert c.expect[2] == 0 and c.expect[0] and c.expect[1]
        assert len(c.expect[0]) % 2 == 0 and len(c.expect[1]) % 2 == 0


@pytest.mark.parametrize("level", LEVELS)
def test_filter_and_queue_cases_stay_within_d5_and_d6(level):
    cases = suite.cases(random.Random(3), level)
    first = [c for c in of(cases, "filter_seen") if c.id.startswith("filter_first-")]
    assert first and all(c.expect == (0, 0) for c in first)
    last = {}
    for c in first:
        _slot, fresh, src, num = c.args
        if fresh:
            last.clear()
        assert num > last.get(src, 0)
        assert 1 <= num <= 40
        last[src] = num
    repeats = [c for c in of(cases, "filter_seen") if c.id.startswith("filter_repeat-")]
    assert repeats
    calls, last_pos = [], {}
    for c in repeats:
        _slot, fresh, src, num = c.args
        if fresh:
            calls, last_pos = [], {}
        want = 1 if num in last_pos else 0
        assert c.expect == (want, 0)
        if want:
            assert 2 <= len(calls) - last_pos[num] <= 16
        last_pos[num] = len(calls)
        calls.append(num)
    # queue: the probe finds the depth; a 100-deep and a 64-deep queue are told apart
    pushes = [c for c in of(cases, "queue_push") if c.id.startswith("queue_push-probe-")]
    assert len(pushes) == suite.PROBE_PUSHES and suite.PROBE_PUSHES > 100
    assert suite.MIN_DEPTH == 16 and suite.MAX_DEPTH == 64
    depth = [c for c in of(cases, "queue_depth")]
    assert len(depth) == 1 and depth[0].args == (0,)
    assert not any(c.id.startswith("queue_push-probe-") and c.args[2] != 1 for c in pushes)


@pytest.mark.parametrize("level", LEVELS)
def test_each_run_draws_anew_and_only_the_drawn_cases(level):
    a, b = suite.cases(level=level), suite.cases(level=level)
    fixed_a = {c.id: c.args for c in a if not c.id.startswith(DRAWN)}
    fixed_b = {c.id: c.args for c in b if not c.id.startswith(DRAWN)}
    assert fixed_a == fixed_b
    drawn_a = [c for c in a if c.id.startswith(DRAWN)]
    drawn_b = [c for c in b if c.id.startswith(DRAWN)]
    assert any(x.args != y.args for x, y in zip(drawn_a, drawn_b))
    assert all(x.id.startswith(DRAWN) for x in drawn_a)
    for c in drawn_a:
        if c.show:
            assert "arguments" in c.show and "expected" not in c.show.lower()


def test_known_answers_are_fixed():
    for level in LEVELS:
        a = suite.cases(random.Random(10), level)
        b = suite.cases(random.Random(11), level)
        fixed_a = {c.id: c.args for c in a if not c.id.startswith(DRAWN)}
        fixed_b = {c.id: c.args for c in b if not c.id.startswith(DRAWN)}
        assert fixed_a == fixed_b


def test_no_third_level():
    with pytest.raises(ValueError):
        suite.cases(level=3)


class Recorder:
    def __init__(self):
        self.rows = []

    def check(self, id_, title, ok, **more):
        self.rows.append((id_, title, ok, more))
        return ok


def wrong_values(call):
    if call == "crc":
        return (7,)
    if call in ("check", "filter_seen", "queue_depth"):
        return (7, 7)
    if call == "check_out":
        return (7, 7, 7, b"", 7)
    if call in ("parser_whole", "parser_bytes", "parser_chunks"):
        return (b"", 7)
    if call == "parser_two":
        return (b"", b"", 7)
    if call == "queue_push":
        return (7, 7, 7)
    if call == "queue_pop":
        return (7, 7, 7, b"", 7)
    raise AssertionError(call)


def verdict(bad):
    cases = suite.cases(random.Random(3), 1)
    return hostjudge.Verdict([
        hostjudge._judge_values(c, wrong_values(c.call))
        if bad else hostjudge.CaseResult(c.id, True, "")
        for c in cases])


def test_at_most_twelve_rows_that_name_call_arguments_and_returned_value():
    out = Recorder()
    assert suite.check(out, verdict(True), "title") is False
    (id_, title, ok, more), = out.rows
    assert (id_, title, ok, more["group"]) == ("host-tests", "title", False, "build")
    lines = more["evidence"]
    assert len(suite.GROUPS) <= 12 and len(lines) == len(suite.GROUPS)
    need = next(x for x in lines if x.startswith("sg_parser_feed"))
    assert "returned " in need and "arguments " in need
    for line in lines:
        assert "expect" not in line
        if "first:" in line:
            assert "returned " in line and "arguments " in line
            assert line.startswith("sg_")


def test_a_right_answer_everywhere_gives_rows_without_a_failure():
    out = Recorder()
    cases = suite.cases(random.Random(3), 1)
    good = hostjudge.Verdict([hostjudge.CaseResult(c.id, True, "") for c in cases])
    assert suite.check(out, good, "title") is True
    assert not any("first:" in x for x in out.rows[0][3]["evidence"])
