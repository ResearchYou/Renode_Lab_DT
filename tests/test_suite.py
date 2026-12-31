"""The grader's host-suite cases: every expectation agrees with the model, the counts and shapes
of each function, the corners that are not judged stay unjudged, and each run draws anew."""
import random
import sys
import zlib
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted" / "model"), str(ROOT / "trusted" / "native"),
                str(Path.home() / "Renode_Lab_DT-factory/factory/kit")]

import cargo  # noqa: E402
import suite  # noqa: E402

LEVELS = (1, 2)
FUNCTIONS = {"code", "newer", "pack", "correct", "check"}


def draws(level, count=50):
    for i in range(count):
        yield suite.cases(random.Random(i), level)


def of(cases, call):
    return [c for c in cases if c.call == call]


@pytest.mark.parametrize("level", LEVELS)
def test_ids_are_unique_and_name_their_function(level):
    for cases in draws(level):
        assert len({c.id for c in cases}) == len(cases)
        assert {c.id.split("-")[0] for c in cases} == FUNCTIONS
        assert all(len(c.args) <= 3 for c in cases)


@pytest.mark.parametrize("level", LEVELS)
def test_code_cases(level):
    cases = suite.cases(random.Random(1), level)
    rows = of(cases, "code")
    assert len(rows) == 16
    assert [c.expect for c in rows] == [cargo.ecc(c.args[0]) for c in rows]
    assert all(len(c.args[0]) == 248 for c in rows)
    assert rows[0].args[0] == bytes(248) and rows[1].args[0] == b"\xff" * 248
    one = [c for c in rows if "one" in c.id]
    assert len(one) == 8 and all(c.args[0].count(0) in range(247, 249) for c in one)
    blocks = [c for c in rows if "drawn" in c.id and "one" not in c.id]
    assert len(blocks) == 6 and all(c.args[0] != b"\xff" * 248 for c in blocks)


@pytest.mark.parametrize("level", LEVELS)
def test_newer_cases(level):
    cases = suite.cases(random.Random(2), level)
    rows = of(cases, "newer")
    assert len(rows) == 19
    for c in rows:
        seq, have, have_seq = c.args
        assert 0 <= seq <= 0xFFFFFFFF and 0 <= have_seq <= 0xFFFFFFFF and have in (0, 1)
        assert c.expect == int((not have) or seq > have_seq)
    nohave = [c for c in rows if not c.args[1]]
    assert len(nohave) == 5 and all(c.expect == 1 for c in nohave)
    above = next(c for c in rows if c.id == "newer-one-above")
    below = next(c for c in rows if c.id == "newer-one-below")
    assert above.args[0] == above.args[2] + 1 and above.expect == 1
    assert below.args[0] == below.args[2] - 1 and below.expect == 0
    assert len([c for c in rows if c.id.startswith("newer-drawn")]) == 6
    # one pair at least on either side of 2^31, both ways: where a signed comparison turns round
    across = {(c.args[0] >= 2**31, c.expect) for c in rows
              if c.args[1] and (c.args[0] >= 2**31) != (c.args[2] >= 2**31)}
    assert across >= {(True, 1), (False, 0)}


def test_numbers_that_are_not_judged_are_never_asked():
    for level in LEVELS:
        for cases in draws(level):
            for c in of(cases, "newer"):
                if c.args[1]:
                    distance = abs(c.args[0] - c.args[2])
                    assert 0 < distance < 2**31, c.id
                    assert c.expect == int(((c.args[0] - c.args[2]) & 0xFFFFFFFF) < 2**31)
    for seq, have_seq in ((7, 7), (0, 2**31), (4000000000, 0)):
        with pytest.raises(ValueError):
            suite._newer_expect(seq, True, have_seq)


@pytest.mark.parametrize("level", LEVELS)
def test_pack_cases(level):
    cases = suite.cases(random.Random(3), level)
    rows = of(cases, "pack")
    assert len(rows) == 108
    lnps = sorted({c.args[0] for c in rows})
    assert 0 in lnps and 95 in lnps and len(lnps) == 6
    assert all(0 <= lpn < 96 for lpn in lnps)
    seqs = {c.args[1] for c in rows}
    assert {1, 255, 256, 65536, 0xFFFFFFFF} <= seqs
    datas = {c.args[2] for c in rows}
    assert b"\xff" * 192 in datas and b"\x00" * 192 in datas
    for c in rows:
        lpn, seq, data = c.args
        assert 0 <= lpn < 96 and 0 <= seq <= 0xFFFFFFFF and len(data) == 192
        head, crc, code, tail, padding, body = c.expect
        assert head + body + crc + padding + code + tail == cargo.pack(lpn, seq, data)
        assert f"lpn {lpn}, seq {seq}," in c.show


@pytest.mark.parametrize("level", LEVELS)
def test_correct_cases(level):
    cases = suite.cases(random.Random(4), level)
    rows = of(cases, "correct")
    assert len(rows) == 28
    assert rows[0].id == "correct-clean"
    names = " ".join(c.id for c in rows)
    for field in ("lpn", "seq", "data", "crc", "bytes202-247"):
        assert field in names
    for b in range(12):
        assert sum(c.id.endswith(f"-code-bit{b}") for c in rows) == 1
    assert len([c for c in rows if c.id.endswith("-data")]) >= 2
    for c in rows:
        if c.id == "correct-clean":
            page = c.args[0]
            assert c.expect((suite.CLEAN, page)) is True
            assert c.expect((suite.CORRECTED, page)) is False
            broken = bytearray(page)
            broken[100] ^= 1
            assert c.expect((suite.CLEAN, bytes(broken))) is False
            continue
        state, fixed = cargo.correct(c.args[0])
        assert state == "corrected"
        assert c.expect((suite.CORRECTED, fixed)) is True
        assert c.expect((suite.CLEAN, fixed)) is False
        if "-code-bit" in c.id:
            # a design that leaves the flipped check bit in the code word is accepted
            assert c.expect((suite.CORRECTED, c.args[0])) is True


@pytest.mark.parametrize("level", LEVELS)
def test_check_cases(level):
    cases = suite.cases(random.Random(5), level)
    rows = of(cases, "check")
    assert len(rows) == 64
    ids = {c.id for c in rows}
    assert {"check-blank", "check-packed", "check-mark-packed", "check-mark-blank",
            "check-wrong-crc", "check-lpn-96", "check-lpn-65535",
            "check-two-one-byte", "check-two-data-and-code"} <= ids
    assert len([c for c in rows if c.id.startswith("check-cut-drawn")]) == 3
    assert len([c for c in rows if c.id.startswith("check-cut-")]) == 6
    assert len([c for c in rows if c.id.startswith("check-junk")]) == 4
    late = [c for c in rows if c.id.startswith("check-late-")]
    assert [c.id[11:] for c in late] == ["word", "filler", "two", "moved", "drawn-0", "drawn-1"]
    assert all("cut after 249 bytes" in c.show for c in late[:4])
    for c in rows:
        page = c.args[0]
        assert len(page) == 256
        if c.id == "check-blank":
            assert c.expect((suite.BLANK, 0, 0, page)) is True
            assert c.expect((suite.GOOD, 0, 0, page)) is False
        elif c.id == "check-mark-blank":
            assert c.expect((suite.BLANK, 0, 0, page)) is True
            assert c.expect((suite.BAD, 0, 0, page)) is True
            assert c.expect((suite.GOOD, 0, 0, page)) is False
        elif c.id == "check-packed":
            kind, lpn, seq, data, _ = cargo.check(page)
            assert kind == "good"
            good = (suite.GOOD, lpn, seq, page)
            assert c.expect(good) is True
            assert c.expect((suite.GOOD, lpn ^ 1, seq, page)) is False
            bad_data = bytearray(page)
            bad_data[10] ^= 1
            assert c.expect((suite.GOOD, lpn, seq, bytes(bad_data))) is False
        elif c.id.startswith("check-two-"):
            assert c.expect((suite.BAD, 0, 0, page)) is True
            assert c.expect((suite.GOOD, 0xFFFF, 0, page)) is False
        elif c.id.startswith("check-cut-"):
            assert cargo.check(page)[0] == "bad"
            assert c.expect((suite.BAD, 0, 0, page)) is True
            assert c.expect((suite.GOOD, 0, 0, page)) is False
        elif c.id.startswith("check-late-"):
            # the CRC matches as the bytes stand; the depot asks the code word first
            lpn, seq = int.from_bytes(page[:2], "little"), int.from_bytes(page[2:6], "little")
            assert zlib.crc32(page[:198]) == int.from_bytes(page[198:202], "little") and lpn < 96
            good = {"word": True, "filler": True, "two": False, "moved": False}.get(
                c.id[11:], cargo.check(page)[0] == "good")
            assert (cargo.check(page)[0] == "good") is good
            assert c.expect((suite.GOOD, lpn, seq, page)) is good
            assert c.expect((suite.BAD, 0, 0, page)) is not good
        elif c.id.startswith("check-junk-"):
            assert cargo.check(page)[0] == "bad" and page[250:] == b"\xff" * 6
        elif c.id in ("check-wrong-crc", "check-lpn-96", "check-lpn-65535"):
            assert cargo.check(page)[0] == "bad"
            assert c.expect((suite.BAD, 0, 0, page)) is True
            assert c.expect((suite.BLANK, 0, 0, page)) is False
        else:
            kind, lpn, seq, data, _ = cargo.check(page)
            if c.id == "check-mark-packed":
                assert kind == "good"
            fixed = cargo.correct(page)[1]
            assert c.expect((suite.GOOD, lpn, seq, fixed)) is True
            assert c.expect((suite.BAD, 0, 0, fixed)) is False


@pytest.mark.parametrize("level", LEVELS)
def test_each_run_draws_anew(level):
    a, b = suite.cases(level=level), suite.cases(level=level)
    for call in ("code", "newer", "pack", "correct", "check"):
        assert [c.args for c in of(a, call)] != [c.args for c in of(b, call)], call


def test_no_third_level():
    with pytest.raises(ValueError):
        suite.cases(level=3)


def test_worked_examples_of_section_7():
    p = bytearray(248)
    assert cargo.ecc(bytes(p)) == 0xF000
    p[0] = 1
    assert cargo.ecc(bytes(p)) == 0xF803
    p[0] = 2
    assert cargo.ecc(bytes(p)) == 0xF805
    p[0] = 3
    assert cargo.ecc(bytes(p)) == 0xF006
    p = bytearray(248)
    p[0] = 0x10
    assert cargo.ecc(bytes(p)) == 0xF809
    p = bytearray(248)
    p[247] = 0x80
    assert cargo.ecc(bytes(p)) == 0xFFCB
    assert zlib.crc32(b"123456789") == 0xCBF43926 and cargo.crc(b"123456789") == 0xCBF43926
    page = cargo.pack(5, 100, b"x" * 192)
    assert cargo.check(page)[:4] == ("good", 5, 100, b"x" * 192)
    a = bytes([0xF0]) + b"\xff" * (cargo.PAGE - 1)
    b = bytes([0x5A]) + b"\xff" * (cargo.PAGE - 1)
    assert cargo.Chip._and(a, b)[0] == 0x50
