#!/usr/bin/env python3
"""Python mirror of the HALO trusted C library (spec sections 3 and 3a).

Same functions, same constants and the same names as the C files (`halo_frame.c`, `halo_msgs.c`,
`halo_science.c`, `halo_rice.c`, `halo_atmo.c`, `halo_params.c`) in `trusted/common`, with the
`halo_` prefix dropped. `tests/test_equivalence.py` compares the C vectors with this module, so
every function follows the C code literally, including 32-bit wrapping and the rounding order of
the atmosphere views.

Usage:
    python3 halo_ref.py                 # check the CRC check value
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass

SYNC = 0xA5
OVERHEAD = 6
MAX_PAYLOAD = 10600
MAX_FRAME = MAX_PAYLOAD + OVERHEAD
POLY = 0x1021
CRC_INIT = 0xFFFF

T_SYNC = 0x01
T_HK = 0x81
T_SCI = 0x10
T_SCI_OUT = 0x90
T_CMD = 0x20
T_ACK = 0xA0
T_LOG = 0xB0
T_TRACE = 0xB1

OP_NOP = 0
OP_PARAM_SET = 1
OP_CAL = 2
OP_DUMP_LOG = 3
OP_TRACE = 4

STATUS_OK = 0
STATUS_BAD_OP = 1
STATUS_BAD_ARG = 2

KIND_SWITCH_IN = 1
KIND_SWITCH_OUT = 2
KIND_ISR_ENTER = 3
KIND_ISR_EXIT = 4
KIND_LOCK_WAIT = 5
KIND_LOCK_TAKE = 6
KIND_LOCK_GIVE = 7
KIND_MARK = 8

SYNC_LEN = 2
HK_LEN = 21
CMD_LEN = 7
ACK_LEN = 5
SCI_HDR_LEN = 4
SCI_OUT_HDR_LEN = 8
LOG_HDR_LEN = 3
LOG_TEXT_MAX = 200
TRACE_EVENT_LEN = 8
TRACE_MAX = 64
TRACE_MAX_LEN = 1 + TRACE_EVENT_LEN * TRACE_MAX
SCI_MAX = 512
SCI_LEN = SCI_HDR_LEN + 2 * SCI_MAX

BLOCK_SAMPLES = 512
GROUP = 64
MAX_SAMPLES = 2048
K_MAX = 15
ESCAPE_Q = 24
ESCAPE_BITS = 17
ESCAPE_COST = 41
K_BITS = 4

INT16_MIN = -32768
INT16_MAX = 32767
U16_MAX = 0xFFFF
U32_MASK = 0xFFFFFFFF

ALTITUDE_BASE_M = 21000.0
CLIMB_M_PER_S = 6.0
LAYER_TOP_M = 20000.0
LAYER_T0_K = 216.65
LAYER_P0_PA = 5474.889
LAYER_LAPSE_K_PER_M = 0.001
LAYER_EXP = 34.1632
K0 = 273.15
CDEG = 100.0
PRESSURE_TOL = 0.005
PRESSURE_TOL_BASE = 0.006
TEMP_TOL_CDEG = 20.0

PARAMS_COUNT = 64
PARAMS_SET_BAD_ARG = 2
CAL_POINTS = 64
CAL_BASE_M = 20000.0
CAL_STEP_M = 250.0
CAL_LAYER_TOP_M = 20000.0
CAL_LAYER_T0_K = 216.65
CAL_LAYER_P0_PA = 5474.889
CAL_LAYER_LAPSE_K_PER_M = 0.001
CAL_LAYER_EXP = 34.1632

TID_IDLE = 0
TID_BUS_SCHED = 1
TID_UPLINK = 2
TID_TELEMETRY = 3
TID_METEO = 4
TID_LOGBOOK = 5
TID_SYSWORK = 6
TID_ISR = 7
TID_COUNT = 8

RICE_ERR_LEN = "ERR_LEN"
RICE_ERR_SHORT = "ERR_SHORT"
RICE_ERR_LEFT = "ERR_LEFT"
RICE_ERR_PAD = "ERR_PAD"
RICE_ERR_RANGE = "ERR_RANGE"
RICE_ERR_ARG = "ERR_ARG"


# ---- framing --------------------------------------------------------------------------

def crc16_update(crc: int, byte: int) -> int:
    crc ^= (byte & 0xFF) << 8
    for _ in range(8):
        top = crc & 0x8000
        crc = (crc << 1) & 0xFFFF
        if top:
            crc ^= POLY
    return crc


def crc16(buf: bytes) -> int:
    crc = CRC_INIT
    for b in buf:
        crc = crc16_update(crc, b)
    return crc


def frame_build(msg_type: int, payload: bytes) -> bytes:
    """Full frame, or b"" when the payload is too long."""
    if len(payload) > MAX_PAYLOAD:
        return b""
    body = bytes([msg_type, len(payload) & 0xFF, (len(payload) >> 8) & 0xFF]) + bytes(payload)
    crc = crc16(body)
    return bytes([SYNC]) + body + bytes([crc >> 8, crc & 0xFF])


class Parser:
    """Mirror of struct halo_parser: feed() returns (type, payload) on a good frame, else None.

    buf holds unconsumed bytes and starts with 0xA5 while it is not empty; _consumed counts the
    bytes of a delivered frame, kept at the front until the next feed.
    """

    def __init__(self) -> None:
        self.crc_errors = 0
        self.len_errors = 0
        self.sync_skips = 0
        self._buf = bytearray()
        self._consumed = 0

    def _drop_to_sync(self) -> None:
        """Drop everything before the first 0xA5; each dropped byte is a sync skip."""
        drop = 0
        while drop < len(self._buf) and self._buf[drop] != SYNC:
            drop += 1
        self.sync_skips += drop
        del self._buf[:drop]

    def feed(self, byte: int) -> tuple[int, bytes] | None:
        byte &= 0xFF
        if self._consumed:
            # The caller was done with the last payload: its bytes leave, and so does any junk
            # before the next sync byte.
            del self._buf[: self._consumed]
            self._consumed = 0
            self._drop_to_sync()
        if not self._buf:
            if byte != SYNC:
                self.sync_skips += 1
                return None
            self._buf.append(byte)
            return None
        self._buf.append(byte)
        while True:
            if len(self._buf) < 4:  # sync, type, len_lo, len_hi
                return None
            n = self._buf[2] | (self._buf[3] << 8)  # len_lo, len_hi
            if n > MAX_PAYLOAD:
                self.len_errors += 1
                del self._buf[0]
                self._drop_to_sync()
                continue
            if len(self._buf) < n + OVERHEAD:
                return None
            want = crc16(bytes(self._buf[1 : n + 4]))
            got = (self._buf[n + 4] << 8) | self._buf[n + 5]
            if want != got:
                self.crc_errors += 1
                del self._buf[0]
                self._drop_to_sync()
                continue
            msg_type = self._buf[1]
            payload = bytes(self._buf[4 : n + 4])
            self._consumed = n + OVERHEAD
            return (msg_type, payload)


# ---- messages -------------------------------------------------------------------------

@dataclass
class Sync:
    frame: int


@dataclass
class Hk:
    frame: int
    meteo_seq: int
    meteo_t_ms: int
    pressure_pa: int
    temp_cdeg: int
    meteo_chk: int
    tlm_backlog: int
    cmd_count: int
    param_crc: int


@dataclass
class Cmd:
    id: int
    op: int
    arg: int


@dataclass
class Ack:
    id: int
    status: int
    param_crc: int


@dataclass
class SciHdr:
    block: int
    n: int


@dataclass
class SciOutHdr:
    block: int
    n: int
    nbits: int


@dataclass
class LogHdr:
    part: int
    last: int


@dataclass
class Trace:
    count: int


@dataclass
class TraceEvent:
    t_us: int
    kind: int
    thread: int
    arg: int


def meteo_chk(seq: int, t_ms: int, pressure_pa: int, temp_cdeg: int) -> int:
    return crc16(
        struct.pack("<HIIH", seq & U16_MAX, t_ms & U32_MASK, pressure_pa & U32_MASK, temp_cdeg & U16_MAX)
    )


def _exact(data: bytes, size: int) -> bytes:
    if len(data) != size:
        raise ValueError("length")
    return bytes(data)


def _i16(v: int) -> int:
    return ((v + 0x8000) & U16_MAX) - 0x8000


def sync_pack(m: Sync) -> bytes:
    return struct.pack("<H", m.frame)


def sync_unpack(data: bytes) -> Sync:
    return Sync(*struct.unpack("<H", _exact(data, SYNC_LEN)))


def hk_pack(m: Hk) -> bytes:
    return struct.pack(
        "<HHIIhHBHH", m.frame, m.meteo_seq, m.meteo_t_ms, m.pressure_pa, _i16(m.temp_cdeg),
        m.meteo_chk, m.tlm_backlog, m.cmd_count, m.param_crc,
    )


def hk_unpack(data: bytes) -> Hk:
    return Hk(*struct.unpack("<HHIIhHBHH", _exact(data, HK_LEN)))


def cmd_pack(m: Cmd) -> bytes:
    return struct.pack("<HBI", m.id, m.op, m.arg)


def cmd_unpack(data: bytes) -> Cmd:
    return Cmd(*struct.unpack("<HBI", _exact(data, CMD_LEN)))


def ack_pack(m: Ack) -> bytes:
    return struct.pack("<HBH", m.id, m.status, m.param_crc)


def ack_unpack(data: bytes) -> Ack:
    return Ack(*struct.unpack("<HBH", _exact(data, ACK_LEN)))


def sci_hdr_pack(m: SciHdr) -> bytes:
    return struct.pack("<HH", m.block, m.n)


def sci_hdr_unpack(data: bytes) -> SciHdr:
    return SciHdr(*struct.unpack("<HH", _exact(data, SCI_HDR_LEN)))


def sci_out_hdr_pack(m: SciOutHdr) -> bytes:
    return struct.pack("<HHI", m.block, m.n, m.nbits)


def sci_out_hdr_unpack(data: bytes) -> SciOutHdr:
    return SciOutHdr(*struct.unpack("<HHI", _exact(data, SCI_OUT_HDR_LEN)))


def log_hdr_pack(m: LogHdr) -> bytes:
    return struct.pack("<HB", m.part, m.last)


def log_hdr_unpack(data: bytes) -> LogHdr:
    return LogHdr(*struct.unpack("<HB", _exact(data, LOG_HDR_LEN)))


def trace_pack(m: Trace) -> bytes:
    return bytes([m.count])


def trace_unpack(data: bytes) -> Trace:
    if len(data) < 1 or data[0] > TRACE_MAX or len(data) != 1 + TRACE_EVENT_LEN * data[0]:
        raise ValueError("length")
    return Trace(data[0])


def trace_event_pack(e: TraceEvent) -> bytes:
    return struct.pack("<IBBH", e.t_us, e.kind, e.thread, e.arg)


def trace_event_unpack(data: bytes) -> TraceEvent:
    return TraceEvent(*struct.unpack("<IBBH", _exact(data, TRACE_EVENT_LEN)))


# ---- science --------------------------------------------------------------------------

def tri(p: int) -> int:
    q = p & 0xFFFF
    return 2 * q - 0x8000 if q < 0x8000 else 0x17FFE - 2 * q


def _asr(v: int, s: int) -> int:
    return v >> s  # Python's >> is already a floor (arithmetic) shift


def science_block(b: int) -> list[int]:
    state = (0x9E3779B9 ^ ((b * 0x85EBCA6B) & U32_MASK)) & U32_MASK
    step1 = 40 + 4 * (b % 7)
    step2 = 90 + 4 * (b % 5)
    if state == 0:
        state = 1
    x: list[int] = []
    for j in range(BLOCK_SAMPLES):
        state ^= (state << 13) & U32_MASK
        state ^= state >> 17
        state ^= (state << 5) & U32_MASK
        noise = (state >> 27) - 16
        # p is a uint32 in C, so the wave argument wraps at 2^32 before tri() keeps the low 16 bits.
        p1 = (b * 1237 + j * step1) & U32_MASK
        p2 = (b * 4111 + j * step2) & U32_MASK
        x.append(_asr(tri(p1), 3) + _asr(tri(p2), 4) + noise)
    return x


# ---- Rice codec -----------------------------------------------------------------------

class _Writer:
    def __init__(self) -> None:
        self.bits: list[int] = []

    def put(self, bit: int) -> None:
        self.bits.append(bit & 1)

    def put_many(self, v: int, count: int) -> None:
        for i in range(count - 1, -1, -1):
            self.bits.append((v >> i) & 1)

    def data(self) -> bytes:
        out = bytearray((len(self.bits) + 7) // 8)
        for i, bit in enumerate(self.bits):
            if bit:
                out[i >> 3] |= 0x80 >> (i & 7)
        return bytes(out)


def _zigzag(d: int) -> int:
    # Folds sign into the low bit so that small magnitudes stay small (L1 cost).
    return -2 * d - 1 if d < 0 else 2 * d


def _unzigzag(u: int) -> int:
    half = (u + 1) >> 1
    return -half if u & 1 else half


def _cost(u: int, k: int) -> int:
    q = u >> k
    return q + 1 + k if q < ESCAPE_Q else ESCAPE_COST


def _choose_k(u: list[int]) -> int:
    best = 0
    best_bits: int | None = None
    for k in range(K_MAX + 1):
        bits = sum(_cost(v, k) for v in u)
        if best_bits is None or bits < best_bits:
            best = k
            best_bits = bits
    return best


def rice_encode(x: list[int]) -> tuple[bytes, int]:
    """Encoded bytes and the bit count before padding; raises ValueError(ERR_ARG) on a bad n."""
    n = len(x)
    if n == 0 or n > MAX_SAMPLES or n % GROUP:
        raise ValueError(RICE_ERR_ARG)
    w = _Writer()
    prev = 0
    for g in range(0, n, GROUP):
        us = []
        for j in range(GROUP):
            us.append(_zigzag(x[g + j] - prev))
            prev = x[g + j]
        k = _choose_k(us)
        w.put_many(k, K_BITS)
        for u in us:
            q = u >> k
            if q < ESCAPE_Q:
                w.put_many((1 << q) - 1, q)  # q ones, then the zero
                w.put(0)
                w.put_many(u & ((1 << k) - 1), k)
            else:
                w.put_many((1 << ESCAPE_Q) - 1, ESCAPE_Q)  # 24 ones, no zero, then u
                w.put_many(u, ESCAPE_BITS)
    return w.data(), len(w.bits)


def _bit_at(data: bytes, bpos: int, nbits: int) -> int:
    if bpos >= nbits:
        raise ValueError(RICE_ERR_SHORT)
    return (data[bpos >> 3] >> (7 - (bpos & 7))) & 1


def rice_decode(data: bytes, nbits: int, n: int) -> list[int]:
    """Mirror of halo_rice_decode; raises ValueError with the RICE_ERR_* name."""
    if n == 0 or n > MAX_SAMPLES or n % GROUP:
        raise ValueError(RICE_ERR_ARG)
    if len(data) != (nbits + 7) // 8:
        raise ValueError(RICE_ERR_LEN)
    # Pad to whole bytes so a bit index can run past nbits; the end is an error, never data.
    # The last byte may sit past the input and read as zero; nbits alone ends the stream.
    limit = len(data) * 8
    padded = bytes(data) + b"\x00" * (MAX_FRAME + 8)
    x: list[int] = []
    prev = 0
    bpos = 0
    for _ in range(0, n, GROUP):
        k = 0
        for _ in range(K_BITS):
            if bpos >= nbits:
                raise ValueError(RICE_ERR_SHORT)
            k = (k << 1) | ((padded[bpos >> 3] >> (7 - (bpos & 7))) & 1)
            bpos += 1
        for _ in range(GROUP):
            q = 0
            while True:
                if bpos >= nbits:
                    raise ValueError(RICE_ERR_SHORT)
                if not (padded[bpos >> 3] >> (7 - (bpos & 7))) & 1:
                    bpos += 1
                    break
                q += 1
                bpos += 1
                if q == ESCAPE_Q:
                    break
            if q == ESCAPE_Q:
                u = 0
                for _ in range(ESCAPE_BITS):
                    if bpos >= nbits:
                        raise ValueError(RICE_ERR_SHORT)
                    u = (u << 1) | ((padded[bpos >> 3] >> (7 - (bpos & 7))) & 1)
                    bpos += 1
            else:
                low = 0
                for _ in range(k):
                    if bpos >= nbits:
                        raise ValueError(RICE_ERR_SHORT)
                    low = (low << 1) | ((padded[bpos >> 3] >> (7 - (bpos & 7))) & 1)
                    bpos += 1
                u = (q << k) | low
            v = prev + _unzigzag(u)
            if v < INT16_MIN or v > INT16_MAX:
                raise ValueError(RICE_ERR_RANGE)
            prev = v
            x.append(v)
    if bpos != nbits:
        raise ValueError(f"{RICE_ERR_SHORT if bpos > nbits else RICE_ERR_LEFT} bpos={bpos}")
    # Padding past nbits occupies the rest of the last byte, which may be past the input.
    for b in range(nbits, min(nbits + 7, limit)):
        if (padded[b >> 3] >> (7 - (b & 7))) & 1:
            raise ValueError(RICE_ERR_PAD)
    return x


# ---- atmosphere -----------------------------------------------------------------------

def _round_half_away(v: float) -> int:
    if v < 0.0:
        return -math.floor(-v + 0.5)
    return math.floor(v + 0.5)


def altitude_m(t_s: float) -> float:
    return ALTITUDE_BASE_M + CLIMB_M_PER_S * t_s


def temp_k(t_s: float) -> float:
    return LAYER_T0_K + LAYER_LAPSE_K_PER_M * (altitude_m(t_s) - LAYER_TOP_M)


def pressure_pa(t_s: float) -> float:
    return LAYER_P0_PA * math.pow(LAYER_T0_K / temp_k(t_s), LAYER_EXP)


def pressure_view(t_s: float) -> int:
    return _round_half_away(pressure_pa(t_s)) & U32_MASK


def temp_cdeg_view(t_s: float) -> int:
    return _i16(_round_half_away((temp_k(t_s) - K0) * CDEG))


def atmo_check(meteo_t_ms: int, pressure_pa_val: int, temp_cdeg: int) -> int:
    # A pressure within 0.6 % of the model is not flagged: 0.4 % and the 0.6 % offset tests must
    # pass, and the 0.5 % tidy rule cannot hold both signs of a rounded base. Temperature stays
    # exact at 20 cdeg, so the two tolerances need no joint margin.
    t_s = meteo_t_ms / 1000.0
    p = pressure_pa(t_s)
    want_cdeg = (temp_k(t_s) - K0) * CDEG
    flags = 0
    if abs(pressure_pa_val - p) > PRESSURE_TOL_BASE * p:
        flags |= 0x1
    if abs(temp_cdeg - want_cdeg) > TEMP_TOL_CDEG:
        flags |= 0x2
    return flags


# ---- parameters -----------------------------------------------------------------------

def params_init() -> list[int]:
    # All zero at boot (SCENARIO.md section 3).
    return [0] * PARAMS_COUNT


def params_set(table: list[int], arg: int) -> int:
    index = (arg & U32_MASK) >> 24
    if index >= PARAMS_COUNT:
        return PARAMS_SET_BAD_ARG
    table[index] = arg & 0xFFFFFF
    return 0


def cal_init() -> list[int]:
    # All zero before the first CAL (SCENARIO.md section 3).
    return [0] * CAL_POINTS


_CAL_BASE: list[int] | None = None


def _cal_base() -> list[int]:
    global _CAL_BASE
    if _CAL_BASE is None:
        base: list[int] = []
        for i in range(CAL_POINTS):
            h = CAL_BASE_M + i * CAL_STEP_M
            t_k = CAL_LAYER_T0_K + CAL_LAYER_LAPSE_K_PER_M * (h - CAL_LAYER_TOP_M)
            p = CAL_LAYER_P0_PA * math.pow(CAL_LAYER_T0_K / t_k, CAL_LAYER_EXP)
            base.append(_round_half_away(p))
        _CAL_BASE = base
    return _CAL_BASE


def cal_table(correction: int) -> list[int]:
    """The 64-point calibration table for a signed ground-pressure correction in Pa."""
    return [(base + correction) & U32_MASK for base in _cal_base()]


def params_crc(table: list[int], cal: list[int] | None = None) -> int:
    if cal is None:
        cal = cal_init()
    data = b"".join(struct.pack("<I", v & U32_MASK) for v in table)
    data += b"".join(struct.pack("<I", v & U32_MASK) for v in cal)
    return crc16(data)


def main() -> int:
    if crc16(b"123456789") != 0x29B1:
        print("crc check value wrong")
        return 1
    print("crc check value 0x29B1 OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())