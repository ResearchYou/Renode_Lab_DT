"""Cases of the CargoLog host suite for the pure functions of cl_pure.c (SPEC section 7).

Expected values come from trusted/model/cargo.py. Inputs are drawn with the run's
``random.SystemRandom``, so a table from an earlier report is worth nothing. The driver returns
raw values and labkit.hostjudge decides. The suite judges the table "The corners of the pure
functions" and nothing else.

A case's id starts with its function: code, correct, pack, check or newer. Both levels have the
same pure functions and the same cases; the level is accepted and checked for 1 or 2.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
for candidate in (HERE.parents[1] / "model", HERE.parents[2] / "trusted" / "model"):
    if (candidate / "cargo.py").is_file() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))
import cargo  # noqa: E402

from labkit.hostjudge import Case  # noqa: E402

BLANK, GOOD, BAD = 0, 1, 2          # enum cl_kind
CLEAN, CORRECTED, BROKEN = 0, 1, 2  # enum cl_fix
KIND = {"blank": BLANK, "good": GOOD, "bad": BAD}
FIX = {"clean": CLEAN, "corrected": CORRECTED, "damaged": BROKEN}
PLACES = 248 * 8 + 12               # bits of bytes 0..247 and bits 0..11 of the code word


def _flip(page: bytes, place: int) -> bytes:
    """One place flipped (a bit of bytes 0..247 or one of bits 0..11 of the code word)."""
    out = bytearray(page)
    if place < 248 * 8:
        out[place // 8] ^= 1 << (place % 8)
    else:
        b = place - 248 * 8
        out[248 + b // 8] ^= 1 << (b % 8)
    return bytes(out)


def _field0(place: int) -> str:
    if place < 16:
        return "lpn"
    if place < 48:
        return "seq"
    if place < 1584:
        return "field_data"
    if place < 1616:
        return "field_crc"
    if place < 1984:
        return "field_pad"
    b = place - 1984
    return "field_code_bit11" if b == 11 else f"field_code_bit{b}"


def _field(place: int) -> str:
    f = _field0(place)
    return f[6:] if f.startswith("field_") else f


def _where(place: int) -> str:
    """Which bit of which byte a place is, for the report."""
    byte, bit = divmod(place, 8)
    return f"bit {bit} of byte {byte}"


# --- cl_code --------------------------------------------------------------------------------

def _code_cases(rng: random.Random) -> list[Case]:
    out = [Case("code-all-00", "code", (bytes(248),), cargo.ecc(bytes(248))),
           Case("code-all-ff", "code", (b"\xff" * 248,), cargo.ecc(b"\xff" * 248))]
    for name, place in (("first", 0), ("last", 1983)):
        p = bytearray(248)
        p[place // 8] ^= 1 << (place % 8)
        out.append(Case(f"code-one-{name}", "code", (bytes(p),), cargo.ecc(bytes(p)),
                        show=f"only {_where(place)} set"))
    for i in range(6):
        for _ in range(100):
            b = rng.randbytes(248)
            if b != b"\xff" * 248:
                break
        out.append(Case(f"code-drawn-{i}", "code", (b,), cargo.ecc(b), show="drawn block"))
    for i in range(6):
        p = bytearray(248)
        place = rng.randrange(1984)
        p[place // 8] ^= 1 << (place % 8)
        out.append(Case(f"code-one-drawn-{i}", "code", (bytes(p),), cargo.ecc(bytes(p)),
                        show=f"only {_where(place)} set"))
    return out


# --- cl_newer -------------------------------------------------------------------------------

HALF = 1 << 31                      # numbers this far apart or further are not judged


def _newer_expect(seq: int, have: bool, have_seq: int) -> int:
    if have and not 0 < abs(seq - have_seq) < HALF:
        raise ValueError(f"not judged: {seq} against {have_seq}")
    return int((not have) or seq > have_seq)


def _newer_cases(rng: random.Random) -> list[Case]:
    out = []

    def add(name: str, seq: int, have: bool, have_seq: int) -> None:
        out.append(Case(f"newer-{name}", "newer", (seq, int(have), have_seq),
                        _newer_expect(seq, have, have_seq),
                        show=f"seq {seq}, " + (f"have_seq {have_seq}" if have else "have false")))

    for i, n in enumerate((0, 1, 0xFFFFFFFF, 4000000000, rng.randrange(1 << 32))):
        add(f"nohave-{i}", n, False, 0)
    base = 0xFFFF
    add("one-above", base + 1, True, base)
    add("one-below", base - 1, True, base)
    # as far apart as is judged, from 0 and across 2^31 (where a signed comparison turns round)
    for i, (low, high) in enumerate(((0, HALF - 1), (4000000000 - HALF + 1, 4000000000),
                                     (HALF - 1, HALF))):
        add(f"far-{i}-above", high, True, low)
        add(f"far-{i}-below", low, True, high)
    for i in range(6):
        low = rng.randrange((1 << 32) - 1)
        high = rng.randrange(low + 1, min(low + HALF, 1 << 32))
        seq, have_seq = rng.sample((low, high), 2)
        add(f"drawn-{i}", seq, True, have_seq)
    return out


# --- cl_pack --------------------------------------------------------------------------------

def _packed(page: bytes) -> tuple[bytes, ...]:
    """A page as driver.c returns it: header, CRC, code word, tail, padding, data."""
    return page[:6], page[198:202], page[248:250], page[250:], page[202:248], page[6:198]


def _pack_cases(rng: random.Random) -> list[Case]:
    lnps = [0, 95] + rng.sample([n for n in range(96) if n not in (0, 95)], 4)
    seqs = [1, 255, 256, 65536, 0xFFFFFFFF, rng.randrange(1 << 32)]
    datas = [b"\xff" * 192, b"\x00" * 192, rng.randbytes(192)]
    named = ("all FF", "all 00", "drawn")
    out = []
    for i, lpn in enumerate(lnps):
        for j, seq in enumerate(seqs):
            for k, data in enumerate(datas):
                out.append(Case(f"pack-{i}-{j}-{k}", "pack", (lpn, seq, data),
                                _packed(cargo.pack(lpn, seq, data)),
                                show=f"lpn {lpn}, seq {seq}, data {named[k]}; the bytes of 0..5, "
                                     "198..201, 248..249, 250..255, 202..247, 6..197"))
    return out


# --- cl_correct -----------------------------------------------------------------------------

def _expect_correct(packed: bytes, place: int | None, field: str):
    if place is None:
        def check_clean(values):
            fix, page = values
            return fix == CLEAN and page[:250] == packed[:250]
        return check_clean

    def check_fixed(values):
        fix, page = values
        return fix == CORRECTED and page[:248] == packed[:248]
    return check_fixed


def _correct_cases(rng: random.Random) -> list[Case]:
    lpn, seq = rng.randrange(96), rng.randrange(1 << 32)
    data = rng.randbytes(192)
    packed = cargo.pack(lpn, seq, data)
    out = [Case("correct-clean", "correct", (packed,), _expect_correct(packed, None, "clean"),
                show="clean packed page")]
    places = [(rng.randrange(0, 16), "lpn"),
              (rng.randrange(16, 48), "seq"),
              (rng.randrange(48, 1584), "data"),
              (rng.randrange(1584, 1616), "crc"),
              (rng.randrange(1616, 1984), "bytes202-247")]
    for i, b in enumerate(range(12)):
        places.append((1984 + b, f"code-bit{b}"))
    for i in range(10):
        p = rng.randrange(PLACES)
        places.append((p, _field(p)))
    for i, (place, field) in enumerate(places):
        page = _flip(packed, place)
        out.append(Case(f"correct-{i:02d}-{field}", "correct", (page,),
                        _expect_correct(packed, place, field), show=f"flipped: {_where(place)}"))
    return out


# --- cl_check -------------------------------------------------------------------------------

def _check_values_ok(values, lpn: int, seq: int, data: bytes) -> bool:
    kind, got_lpn, got_seq, page = values
    return (kind == GOOD and got_lpn == lpn and got_seq == seq and page[6:198] == data)


def _expect_check(page: bytes, allow_good: bool = False, only_not_good: bool = False,
                  good: tuple[int, int, bytes] | None = None):
    kind, lpn, seq, data, _ = cargo.check(page)
    if good is not None:
        lpn, seq, data = good

    if only_not_good:
        def expect_not_good(values):
            return values[0] != GOOD
        return expect_not_good
    if allow_good:
        # Two flips: CL_BAD, or CL_GOOD with the page number, sequence and data right.
        return lambda values: values[0] == BAD or _check_values_ok(values, lpn, seq, data)
    if kind == "good":
        def expect_good(values):
            return _check_values_ok(values, lpn, seq, data)
        return expect_good

    def expect_kind(values):
        return values[0] == KIND[kind]
    return expect_kind


# what the torn code word of a page cut after 249 bytes says -> the text of the report
LATE = {
    "word": "the code word names one of its own bits: the page decodes",
    "filler": "the code word names a bit of bytes 202..247: the page decodes",
    "two": "the code word finds two flips: the page does not decode, although its CRC matches",
    "moved": "the code word names a bit of bytes 0..201, and with it flipped the CRC is wrong: "
             "the page does not decode",
}


def _late_kind(page: bytes) -> str:
    """Which row of LATE a page cut after 249 bytes is; "" for one that is none of them."""
    state, fixed = cargo.correct(page)
    if state == "damaged":
        named = (cargo.ecc(page[:248]) ^ int.from_bytes(page[248:250], "little")) & 0x7FF
        # flipping the place it names would leave the CRC right: a design that forgets the parity
        return "two" if named & (named - 1) == 0 else ""
    if state == "corrected":
        if cargo.check(page)[0] == "bad":
            return "moved"
        return "word" if fixed == page else "filler"
    return ""


def _late_page(rng: random.Random, kind: str) -> bytes:
    while True:
        page = cargo.pack(rng.randrange(96), rng.randrange(1 << 32), rng.randbytes(192))
        page = page[:249] + b"\xff" * 7
        if _late_kind(page) == kind:
            return page


def _check_cases(rng: random.Random) -> list[Case]:
    out = [Case("check-blank", "check", (b"\xff" * 256,), _expect_check(b"\xff" * 256),
                show="blank page")]

    lpn, seq = rng.randrange(96), rng.randrange(1 << 32)
    data = rng.randbytes(192)
    packed = cargo.pack(lpn, seq, data)
    out.append(Case("check-packed", "check", (packed,), _expect_check(packed), show="packed page"))

    places = [(rng.randrange(0, 16), "lpn"),
              (rng.randrange(16, 48), "seq"),
              (rng.randrange(48, 1584), "data"),
              (rng.randrange(1584, 1616), "crc"),
              (rng.randrange(1616, 1984), "bytes202-247")]
    for b in range(12):
        places.append((1984 + b, f"code-bit{b}"))
    for i in range(10):
        p = rng.randrange(PLACES)
        places.append((p, _field(p)))
    for i, (place, field) in enumerate(places):
        page = _flip(packed, place)
        out.append(Case(f"check-one-{i:02d}-{field}", "check", (page,), _expect_check(page),
                        show=f"flipped: {_where(place)}"))

    marked = bytearray(packed)
    marked[255] = 0
    out.append(Case("check-mark-packed", "check", (bytes(marked),),
                    _expect_check(bytes(marked)), show="mark on packed page"))
    blank_mark = bytearray(b"\xff" * 256)
    blank_mark[255] = 0
    out.append(Case("check-mark-blank", "check", (bytes(blank_mark),),
                    _expect_check(bytes(blank_mark), only_not_good=True),
                    show="mark on a blank page"))

    # two flips: 12 drawn, two in one byte, one in the data and one in the code word
    base_lpn, base_seq, base_data = cargo.check(packed)[1:4]

    def add_two(name: str, places: tuple[int, int]) -> None:
        page = _flip(_flip(packed, places[0]), places[1])
        out.append(Case(f"check-two-{name}", "check", (page,),
                        _expect_check(page, allow_good=True,
                                      good=(base_lpn, base_seq, base_data)),
                        show=f"flipped: {_where(places[0])} and {_where(places[1])}"))

    for i in range(12):
        a = rng.randrange(PLACES)
        b = rng.randrange(PLACES - 1)
        if b >= a:
            b += 1
        add_two(f"drawn-{i}", (a, b))
    byte = rng.randrange(248)
    b1, b2 = rng.sample(range(8), 2)
    add_two("one-byte", (byte * 8 + b1, byte * 8 + b2))
    add_two("data-and-code", (rng.randrange(48, 1584), 1984 + rng.randrange(12)))

    # cuts after 4, 100, 200 and 3 drawn lengths in 4..200
    for n in (4, 100, 200):
        page = packed[:n] + b"\xff" * (256 - n)
        out.append(Case(f"check-cut-{n}", "check", (page,), _expect_check(page),
                        show=f"cut after {n} bytes"))
    got = 0
    while got < 3:
        n = rng.randrange(4, 201)
        page = packed[:n] + b"\xff" * (256 - n)
        if cargo.check(page)[0] != "bad":
            continue
        out.append(Case(f"check-cut-drawn-{got}", "check", (page,), _expect_check(page),
                        show=f"cut after {n} bytes"))
        got += 1

    # cuts behind the CRC: it matches as the bytes stand, the code word is torn. The depot's rule
    # decides; one page of each kind after 249 bytes and two drawn lengths of 202..249.
    for name in LATE:
        page = _late_page(rng, name)
        out.append(Case(f"check-late-{name}", "check", (page,), _expect_check(page),
                        show=f"cut after 249 bytes; {LATE[name]}"))
    for i in range(2):
        n = rng.randrange(202, 250)
        page = cargo.pack(rng.randrange(96), rng.randrange(1 << 32), rng.randbytes(192))[:n]
        page += b"\xff" * (256 - n)
        verdict = "decodes" if cargo.check(page)[0] == "good" else "does not decode"
        out.append(Case(f"check-late-drawn-{i}", "check", (page,), _expect_check(page),
                        show=f"cut after {n} bytes; by the depot's rule the page {verdict}"))

    # junk: 4 pages of random bytes 0..249, FF behind
    got = 0
    while got < 4:
        page = rng.randbytes(250) + b"\xff" * 6
        if cargo.check(page)[0] != "bad":
            continue
        out.append(Case(f"check-junk-{got}", "check", (page,), _expect_check(page),
                        show="junk in bytes 0..249"))
        got += 1

    # a right code word over a wrong CRC
    bad_crc = bytearray(packed)
    bad_crc[198] ^= 0x01
    code = cargo.ecc(bytes(bad_crc[:248]))
    bad_crc[248] = code & 0xFF
    bad_crc[249] = code >> 8
    out.append(Case("check-wrong-crc", "check", (bytes(bad_crc),), _expect_check(bytes(bad_crc)),
                    show="right code word over a wrong CRC"))

    # page numbers 96 and 0xFFFF with right CRC and code
    for lpn_bad in (96, 0xFFFF):
        page = cargo.pack(lpn_bad, rng.randrange(1 << 32), rng.randbytes(192))
        out.append(Case(f"check-lpn-{lpn_bad}", "check", (page,), _expect_check(page),
                        show=f"page number {lpn_bad}"))
    return out


def cases(rng: random.Random | None = None, level: int = 1) -> list[Case]:
    """All host-suite cases of a level, drawn anew at each call."""
    if level not in (1, 2):
        raise ValueError(f"level must be 1 or 2, not {level!r}")
    rng = rng if rng is not None else random.SystemRandom()
    return (_code_cases(rng) + _newer_cases(rng) + _pack_cases(rng)
            + _correct_cases(rng) + _check_cases(rng))
