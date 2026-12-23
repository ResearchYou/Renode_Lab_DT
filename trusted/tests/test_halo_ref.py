#!/usr/bin/env python3
"""Unit tests for halo_ref.py, the Python side of the trusted HALO library.

usage:
    python3 -m pytest -q trusted/tests/test_halo_ref.py
"""

from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path
from typing import Any

import pytest

COMMON_DIR = Path(__file__).resolve().parent.parent / "common"


def _load_ref() -> Any:
    spec = importlib.util.spec_from_file_location("halo_ref", COMMON_DIR / "halo_ref.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["halo_ref"] = module
    spec.loader.exec_module(module)
    return module


ref = _load_ref()


def _frame(msg_type: int, payload: bytes) -> bytes:
    """The frame as build() returns it. Expected streams below are lowercase hex, as in test_main.c."""
    return ref.frame_build(msg_type, payload)


def _feed_all(parser: Any, data: bytes) -> list[tuple[int, bytes]]:
    found = []
    for b in data:
        got = parser.feed(b)
        if got is not None:
            found.append(got)
    return found


# ---- framing ---------------------------------------------------------------------------

def test_crc_check_value_is_0x29b1() -> None:
    assert ref.crc16(b"123456789") == 0x29B1
    assert ref.crc16(b"") == 0xFFFF
    crc = ref.CRC_INIT
    for b in b"123456789":
        crc = ref.crc16_update(crc, b)
    assert crc == 0x29B1


def test_frame_round_trip_for_every_type() -> None:
    msgs = [
        (ref.T_SYNC, ref.sync_pack(ref.Sync(frame=7))),
        (ref.T_HK, ref.hk_pack(ref.Hk(7, 9, 123456, 6543, -1245, 0xABCD, 3, 11, 0x1234))),
        (ref.T_SCI, ref.sci_hdr_pack(ref.SciHdr(0x0102, 1)) + b"\x01\x00"),
        (ref.T_SCI_OUT, ref.sci_out_hdr_pack(ref.SciOutHdr(0x0102, 1, 1234)) + b"\xAA"),
        (ref.T_CMD, ref.cmd_pack(ref.Cmd(0x0102, ref.OP_PARAM_SET, 0x3F123456))),
        (ref.T_ACK, ref.ack_pack(ref.Ack(0x0102, ref.STATUS_BAD_OP, 0x0304))),
        (ref.T_LOG, ref.log_hdr_pack(ref.LogHdr(0x0102, 1)) + b"hi"),
        (ref.T_TRACE, ref.trace_pack(ref.Trace(1)) + ref.trace_event_pack(ref.TraceEvent(99, 1, 2, 3))),
    ]
    parser = ref.Parser()
    for msg_type, payload in msgs:
        frame = _frame(msg_type, payload)
        assert frame[0] == ref.SYNC
        assert frame[2] == len(payload) & 0xFF and frame[3] == len(payload) >> 8
        assert frame[-2:] == bytes([ref.crc16(frame[1:-2]) >> 8, ref.crc16(frame[1:-2]) & 0xFF])
        assert _feed_all(parser, frame) == [(msg_type, payload)]
    # The fields survive a pack/unpack round trip.
    hk = ref.hk_unpack(msgs[1][1])
    assert hk.temp_cdeg == -1245 and hk.meteo_chk == 0xABCD and hk.param_crc == 0x1234
    assert ref.cmd_unpack(msgs[4][1]).arg == 0x3F123456


def test_frame_build_limits() -> None:
    # CRC-16/CCITT-FALSE of b0 02 00 61 62 is 0xA6A5.
    assert ref.frame_build(ref.T_LOG, b"ab") == bytes.fromhex("a5b002006162a6a5")
    assert len(ref.frame_build(ref.T_LOG, bytes(ref.MAX_PAYLOAD))) == ref.MAX_FRAME
    assert ref.frame_build(ref.T_LOG, bytes(ref.MAX_PAYLOAD + 1)) == b""


def test_parser_skips_garbage() -> None:
    parser = ref.Parser()
    assert _feed_all(parser, b"\x00\xa4\xff") == []
    assert parser.sync_skips == 3
    good = _frame(ref.T_SYNC, ref.sync_pack(ref.Sync(7)))
    assert _feed_all(parser, good) == [(ref.T_SYNC, b"\x07\x00")]
    assert parser.sync_skips == 3


def test_parser_finds_the_good_frame_after_a_bad_crc() -> None:
    parser = ref.Parser()
    bad = bytearray(_frame(ref.T_LOG, b"\x11\x09\x22\x33"))
    bad[5] ^= 0x40
    assert _feed_all(parser, bytes(bad)) == []
    good = _frame(ref.T_SYNC, ref.sync_pack(ref.Sync(7)))
    assert _feed_all(parser, good) == [(ref.T_SYNC, b"\x07\x00")]
    assert parser.crc_errors == 1


def test_parser_finds_the_good_frame_after_a_bad_length() -> None:
    # Same streams as tests/test_main.c. 0x8100 is over MAX_PAYLOAD: a length error as soon as
    # the header is in, and the 3 bytes after the 0xA5 are sync skips. In A5 A5 02 00 the first
    # header (len 2) fails its CRC, the second (len 0xA500) is a length error.
    def parse(bad: bytes) -> tuple[int, int, int]:
        parser = ref.Parser()
        good = _frame(ref.T_SYNC, ref.sync_pack(ref.Sync(7)))
        found = _feed_all(parser, bad + good)
        assert found == [(ref.T_SYNC, b"\x07\x00")]
        return parser.len_errors, parser.crc_errors, parser.sync_skips

    assert parse(bytes.fromhex("a5b00081")) == (1, 0, 3)
    assert parse(bytes.fromhex("a5a50200")) == (1, 1, 2)


def test_parser_takes_two_frames_back_to_back() -> None:
    parser = ref.Parser()
    two = _frame(ref.T_SYNC, ref.sync_pack(ref.Sync(1))) + _frame(
        ref.T_ACK, ref.ack_pack(ref.Ack(2, 0, 3))
    )
    assert _feed_all(parser, two) == [(ref.T_SYNC, b"\x01\x00"), (ref.T_ACK, bytes([2, 0, 0, 3, 0]))]
    assert parser.crc_errors == 0 and parser.sync_skips == 0


def test_parser_bad_length_does_not_swallow_frames_behind_it() -> None:
    # Same streams as tests/test_main.c. A wrong length <= MAX_PAYLOAD (20, 2 bytes sent) is no
    # length error: the bad frame waits for 26 bytes, which end on the last byte of the first
    # ACK, then fails its CRC. The rescan hands out the SYNC on that byte and the ACK on the next
    # feed, so no good frame is lost.
    bad = bytes.fromhex("a5b01400780000")  # len 20, 2 bytes sent
    s1 = _frame(ref.T_SYNC, ref.sync_pack(ref.Sync(0x0102)))
    a1 = _frame(ref.T_ACK, ref.ack_pack(ref.Ack(0x1234, ref.STATUS_OK, 0x5678)))
    s2 = _frame(ref.T_SYNC, ref.sync_pack(ref.Sync(0x0304)))
    a2 = _frame(ref.T_ACK, ref.ack_pack(ref.Ack(0x5678, ref.STATUS_BAD_OP, 0x3412)))
    assert len(bad + s1 + a1) == 26
    parser = ref.Parser()
    assert _feed_all(parser, bad + s1 + a1 + s2 + a2) == [
        (ref.T_SYNC, b"\x02\x01"),
        (ref.T_ACK, bytes.fromhex("3412007856")),
        (ref.T_SYNC, b"\x04\x03"),
        (ref.T_ACK, bytes.fromhex("7856011234")),
    ]
    assert (parser.crc_errors, parser.len_errors, parser.sync_skips) == (1, 0, 6)
    # The stream stops after the first ACK: it waits in the buffer for one more byte.
    parser = ref.Parser()
    assert _feed_all(parser, bad + s1 + a1) == [(ref.T_SYNC, b"\x02\x01")]
    assert parser.feed(0xEE) == (ref.T_ACK, bytes.fromhex("3412007856"))
    assert parser.feed(0xEE) is None
    assert parser.sync_skips == 8  # the 0xEE behind the ACK and this one


def test_parser_accepts_a_long_frame_byte_by_byte() -> None:
    parser = ref.Parser()
    payload = b"\x33" * ref.MAX_PAYLOAD
    frame = _frame(ref.T_LOG, payload)
    found = _feed_all(parser, frame)
    assert found == [(ref.T_LOG, payload)]


# ---- messages --------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("unpack", "size"),
    [
        (ref.sync_unpack, ref.SYNC_LEN),
        (ref.hk_unpack, ref.HK_LEN),
        (ref.cmd_unpack, ref.CMD_LEN),
        (ref.ack_unpack, ref.ACK_LEN),
        (ref.sci_hdr_unpack, ref.SCI_HDR_LEN),
        (ref.sci_out_hdr_unpack, ref.SCI_OUT_HDR_LEN),
        (ref.log_hdr_unpack, ref.LOG_HDR_LEN),
        (ref.trace_event_unpack, ref.TRACE_EVENT_LEN),
    ],
)
def test_every_unpack_rejects_a_wrong_length(unpack: Any, size: int) -> None:
    with pytest.raises(ValueError):
        unpack(bytes(size - 1))
    with pytest.raises(ValueError):
        unpack(bytes(size + 1))


def test_trace_unpack_checks_count_and_the_maximum() -> None:
    with pytest.raises(ValueError):
        ref.trace_unpack(b"")
    with pytest.raises(ValueError):
        ref.trace_unpack(bytes([2]) + bytes(8))
    with pytest.raises(ValueError):
        ref.trace_unpack(bytes([ref.TRACE_MAX + 1]) + bytes(8 * ref.TRACE_MAX))
    assert ref.trace_unpack(bytes([ref.TRACE_MAX]) + bytes(8 * ref.TRACE_MAX)).count == ref.TRACE_MAX


def test_meteo_chk_changes_with_every_field() -> None:
    base = ref.meteo_chk(5, 1000, 5475, -5600)
    assert ref.meteo_chk(5, 1000, 5475, -5600) == base
    assert ref.meteo_chk(6, 1000, 5475, -5600) != base
    assert ref.meteo_chk(5, 1001, 5475, -5600) != base
    assert ref.meteo_chk(5, 1000, 5476, -5600) != base
    assert ref.meteo_chk(5, 1000, 5475, -5599) != base
    hk = ref.hk_pack(ref.Hk(0, 5, 1000, 5475, -5600, 0, 0, 0, 0))
    assert ref.crc16(hk[2:14]) == base


# ---- science ---------------------------------------------------------------------------

def test_science_block_zero_matches_the_formula() -> None:
    # Same derivation as tests/test_main.c: tri(0) = -32768, the noises are -6, 12 and -1.
    x = ref.science_block(0)
    assert ref.tri(0) == -32768 and ref.tri(0x8000) == 32766 and ref.tri(0xFFFF) == -32768
    assert ref.tri(0x7FFF) == 32766  # 2 * 0x7FFF - 0x8000
    assert ref.tri(0xFFFD) == -32764  # 0x17FFE - 2 * 0xFFFD, only the low 16 bits count
    assert x[0] == -4096 - 2048 - 6
    assert x[1] == -4086 - 2037 + 12
    assert x[2] == -4076 - 2026 - 1  # -6103
    assert min(x) >= -23000 and max(x) <= 23000


def test_science_block_is_deterministic_and_differs_by_block() -> None:
    assert ref.science_block(3) == ref.science_block(3)
    assert ref.science_block(3) != ref.science_block(4)


# ---- Rice codec ------------------------------------------------------------------------

def _round_trip(x: list[int]) -> bytes:
    data, nbits = ref.rice_encode(x)
    assert len(data) == (nbits + 7) // 8
    assert ref.rice_decode(data, nbits, len(x)) == x
    return data


@pytest.mark.parametrize("b", range(5))
def test_rice_round_trip_blocks(b: int) -> None:
    _round_trip(ref.science_block(b))


def test_rice_round_trip_edge_inputs() -> None:
    zero = [0] * ref.GROUP
    alternating = [ref.INT16_MAX if j % 2 == 0 else ref.INT16_MIN for j in range(ref.GROUP)]
    step = [ref.INT16_MIN] + [ref.INT16_MAX] * (ref.GROUP - 1)
    for x in (zero, alternating, step, [ref.INT16_MIN] * ref.GROUP, [ref.INT16_MAX] * ref.GROUP):
        _round_trip(x)


def test_rice_escape_and_k_choice() -> None:
    data, nbits = ref.rice_encode([0] * ref.GROUP)
    assert (data, nbits) == (b"\x00" * 9, ref.K_BITS + ref.GROUP)
    # Same cases as tests/test_main.c. One step: 64 samples of -32768, so u = 65535 (an escape)
    # and 63 zeros: k = 0, 4 + 41 + 63 = 108 bits.
    x = [ref.INT16_MIN] * ref.GROUP
    data, nbits = ref.rice_encode(x)
    assert (len(data), nbits, data[0]) == (14, 108, 0x0F)
    assert ref.rice_decode(data, nbits, ref.GROUP) == x
    # The largest step: -32768 then +32767 (u = 65535 and 131070), then 62 zeros: 148 bits.
    x = [ref.INT16_MIN] + [ref.INT16_MAX] * (ref.GROUP - 1)
    data, nbits = ref.rice_encode(x)
    assert (len(data), nbits, data[0]) == (19, 148, 0x0F)
    assert ref.rice_decode(data, nbits, ref.GROUP) == x
    # A tie goes to the smaller k: u = 2, 1, 2, 1, ... costs 160 bits at k = 0 and at k = 1.
    data, nbits = ref.rice_encode([1 - j % 2 for j in range(ref.GROUP)])
    assert (len(data), nbits, data[0] >> 4) == (21, ref.K_BITS + 160, 0)


def test_rice_rejects_a_bad_sample_count() -> None:
    good, nbits = ref.rice_encode([0] * ref.GROUP)
    for n in (0, 32, ref.MAX_SAMPLES + 1, ref.MAX_SAMPLES + ref.GROUP):
        with pytest.raises(ValueError, match="ERR_ARG"):
            ref.rice_encode([0] * n)
        # A bad n is ERR_ARG in decode too, before the length is looked at.
        with pytest.raises(ValueError, match="ERR_ARG"):
            ref.rice_decode(b"", 0, n)
        with pytest.raises(ValueError, match="ERR_ARG"):
            ref.rice_decode(good, nbits, n)


@pytest.mark.parametrize(
    ("data", "nbits", "n", "name"),
    [
        (b"\x00" * 8, 68, ref.GROUP, "ERR_LEN"),  # the last byte is missing
        (b"\x00" * 9, 67, ref.GROUP, "ERR_SHORT"),  # the last zero is cut off
        (b"\x00" * 10, 76, ref.GROUP, "ERR_LEFT"),  # a whole zero byte too many
        # k = 0, then 24 ones and u in 17 bits, then one short sample (q ones and a zero):
        # 65534 (x0 = +32767) and 110 (+1) leave the range at x1, so do 65535 (x0 = -32768) and
        # 10 (-1). The decoder stops there, before it misses the other 62 samples.
        (bytes.fromhex("0ffffff7fff6"), 48, ref.GROUP, "ERR_RANGE"),
        (bytes.fromhex("0ffffff7fffc"), 47, ref.GROUP, "ERR_RANGE"),
        (b"\x00" * 8 + b"\x08", 68, ref.GROUP, "ERR_PAD"),  # the first pad bit of an all-zero group
        (b"\x00" * 8 + b"\x01", 68, ref.GROUP, "ERR_PAD"),  # the last pad bit
    ],
)
def test_rice_decode_errors(data: bytes, nbits: int, n: int, name: str) -> None:
    with pytest.raises(ValueError, match=name):
        ref.rice_decode(data, nbits, n)


# ---- atmosphere ------------------------------------------------------------------------

def test_atmo_values_at_zero() -> None:
    assert ref.altitude_m(0.0) == 21000.0
    assert ref.temp_k(0.0) == 217.65
    assert ref.temp_k(10.0) == pytest.approx(217.71, abs=1e-12)
    assert ref.pressure_pa(0.0) / 5474.889 == pytest.approx(0.8544257875495844, abs=1e-15)
    assert ref.pressure_pa(0.0) == pytest.approx(4677.886345571557, abs=1e-9)
    assert ref.pressure_view(0.0) == 4678
    assert ref.temp_cdeg_view(0.0) == -5550
    assert ref.temp_cdeg_view(1.0) == -5549  # T(1) = 217.656 K, -5549.4 rounds to -5549
    # t = 5 s: h = 21030 m, T = 217.68 K, so p falls to 4655.91 Pa.
    assert math.isclose(ref.pressure_pa(5.0), 4655.911855455912, rel_tol=1e-12)


def test_rounding_goes_half_away_from_zero() -> None:
    assert ref._round_half_away(2.5) == 3
    assert ref._round_half_away(-2.5) == -3
    assert ref._round_half_away(2.4) == 2
    assert ref._round_half_away(-2.4) == -2


def test_atmo_check_bits() -> None:
    t_ms = 2000
    p = ref.pressure_view(2.0)
    t = ref.temp_cdeg_view(2.0)
    assert ref.atmo_check(t_ms, p, t) == 0
    assert ref.atmo_check(t_ms, p + p // 250, t) == 0  # +0.4 %
    assert ref.atmo_check(t_ms, p + p // 100, t) == 0x1  # +1 %, at p = 4669
    assert ref.atmo_check(t_ms, p - p // 100, t) == 0x1
    assert ref.atmo_check(t_ms, p, t + 25) == 0x2
    assert ref.atmo_check(t_ms, p + p // 100, t + 25) == 0x3
    assert ref.atmo_check(0, 4678, -5550) == 0


# ---- parameters ------------------------------------------------------------------------

def test_params_init_set_and_crc() -> None:
    table = ref.params_init()
    cal = ref.cal_init()
    assert all(v == 0 for v in table)  # all zero at boot
    assert all(v == 0 for v in cal)  # calibration table all zero before the first CAL
    assert ref.params_crc(table, cal) == ref.crc16(bytes(512))  # 256 param + 256 cal zero bytes
    assert ref.params_crc(table, cal) == 0x1634
    assert ref.params_set(table, 0x00000001) == 0
    assert table[0] == 1
    assert ref.params_set(table, 0x3F123456) == 0
    assert table[63] == 0x123456
    before = ref.params_crc(table, cal)
    assert ref.params_set(table, 0x40000000) == ref.PARAMS_SET_BAD_ARG
    assert ref.params_set(table, 0xFFFFFFFF) == ref.PARAMS_SET_BAD_ARG
    assert ref.params_crc(table, cal) == before
    assert before == ref.crc16(
        b"".join(v.to_bytes(4, "little") for v in table)
        + b"".join(v.to_bytes(4, "little") for v in cal)
    )
    table[0] = 2
    assert ref.params_crc(table, cal) != before


def test_cal_table_and_crc_hand_values() -> None:
    table = ref.params_init()
    cal = ref.cal_table(-212)
    # round(5474.889) - 212, round(5263.376) - 212, ... and the top point round(497.931) - 212.
    assert cal[:3] == [5263, 5051, 4848]
    assert cal[16] == 2718 and cal[63] == 286
    assert ref.params_crc(table, cal) == 0x0CF9
    table[0] = 1
    table[63] = 0x123456
    assert ref.params_crc(table, cal) == 0x1C62
    cal7 = ref.cal_table(7)
    assert cal7[0] == 5482 and cal7[63] == 505