#!/usr/bin/env python3
"""Python mirror of pg_frame.c (spec section 3).

Same constants, same CRC, same parser as the C code; tests/test_equivalence.py feeds both the
same byte streams and requires identical event text, so every function must follow the C code
literally. Nothing here is a second design.

Usage:
    python3 pg_ref.py            # self-check: the CRC-16 check value
"""

from __future__ import annotations

import sys

PG_SYNC = 0x7E
PG_OVERHEAD = 7  # sync + dst + src + type + len + crc16, as in pg_frame.h
PG_MAX_PAYLOAD = 32
PG_MAX_FRAME = PG_OVERHEAD + PG_MAX_PAYLOAD

PG_ADDR_A = 0x0A
PG_ADDR_B = 0x0B
PG_ADDR_IO = 0x10
PG_ADDR_HMI = 0x40

PG_TYPE_INPUT = 0x01
PG_TYPE_OUTPUT = 0x02
PG_TYPE_XSTATE = 0x10
PG_TYPE_STATUS = 0x20
PG_TYPE_HMI = 0x30

PG_INPUT_LEN = 9
PG_OUTPUT_LEN = 8
PG_XSTATE_LEN = 12
PG_STATUS_LEN = 8
PG_HMI_LEN = 1

PG_POLY = 0x1021
PG_CRC_INIT = 0xFFFF

HEADER_LEN = 5
BODY_AT_LEAST = HEADER_LEN + 1  # buf[4], the length, is read at once

TYPE_LENS = {
    PG_TYPE_INPUT: PG_INPUT_LEN,
    PG_TYPE_OUTPUT: PG_OUTPUT_LEN,
    PG_TYPE_XSTATE: PG_XSTATE_LEN,
    PG_TYPE_STATUS: PG_STATUS_LEN,
    PG_TYPE_HMI: PG_HMI_LEN,
}


def pg_type_len(type_: int) -> int:
    """The fixed payload length of type, or 0 when the type is not one of the five."""
    return TYPE_LENS.get(type_, 0)


def put16(p: bytearray, at: int, v: int) -> None:
    p[at] = v & 0xFF
    p[at + 1] = (v >> 8) & 0xFF


def put32(p: bytearray, at: int, v: int) -> None:
    p[at] = v & 0xFF
    p[at + 1] = (v >> 8) & 0xFF
    p[at + 2] = (v >> 16) & 0xFF
    p[at + 3] = (v >> 24) & 0xFF


def get16(p: bytes | bytearray, at: int = 0) -> int:
    return p[at] | (p[at + 1] << 8)


def get32(p: bytes | bytearray, at: int = 0) -> int:
    return p[at] | (p[at + 1] << 8) | (p[at + 2] << 16) | (p[at + 3] << 24)


def pg_crc16(buf: bytes | bytearray, length: int | None = None) -> int:
    """CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF, no reflection, no final xor."""
    crc = PG_CRC_INIT
    stop = len(buf) if length is None else length
    for i in range(stop):
        crc ^= buf[i] << 8
        for _ in range(8):
            top = (crc & 0x8000) != 0
            crc = (crc << 1) & 0xFFFF
            if top:
                crc ^= PG_POLY
    return crc


def pg_frame_build(dst: int, src: int, pdu_type: int, payload: bytes | bytearray) -> bytes:
    """dst | src | type | len | payload, wrapped in sync and CRC-16 (high byte first)."""
    out = bytearray([PG_SYNC, dst, src, pdu_type, len(payload)])
    out += payload
    crc = pg_crc16(bytes(out[1:]))
    out.append((crc >> 8) & 0xFF)
    out.append(crc & 0xFF)
    return bytes(out)


class Holder:
    """Where a parsed frame is written (the C parser takes the caller's struct); a fresh one per
    frame, as the C local is, so nothing that reads it can reach the next frame."""

    __slots__ = ("dst", "src", "type", "payload", "frame")

    def __init__(self) -> None:
        self.dst = 0
        self.src = 0
        self.type = 0
        self.payload = b""
        self.frame = b""


class Parser:
    """Byte-at-a-time parser; a mirror of struct pg_parser. A frame that completes is written to the
    holder `f` (passed byte by byte, as the C parser is) and its delivery value is returned."""

    __slots__ = ("tag", "buf", "crc_errors", "len_errors", "sync_skips", "frames")

    def __init__(self, tag: str) -> None:
        self.tag = tag
        self.buf: list[int] = []
        self.crc_errors = 0
        self.len_errors = 0
        self.sync_skips = 0
        self.frames = 0

    def _drop_to_sync(self) -> None:
        drop = 0
        while drop < len(self.buf) and self.buf[drop] != PG_SYNC:
            drop += 1
        self.sync_skips += drop
        del self.buf[:drop]

    def _drop_frame_start(self) -> None:
        del self.buf[0]
        self._drop_to_sync()

    def feed(self, byte: int, f: Holder) -> int:
        buf = self.buf
        if buf and buf[0] != PG_SYNC:
            self._drop_to_sync()
        if len(buf) == 0:
            if byte != PG_SYNC:
                self.sync_skips += 1
                return 0
            buf.append(byte)
            return 0
        buf.append(byte)
        while True:
            if len(buf) < BODY_AT_LEAST:
                return 0
            n = buf[4]
            want = pg_type_len(buf[3])
            if n > PG_MAX_PAYLOAD or (want != 0 and n != want):
                self.len_errors += 1
                self._drop_frame_start()
                continue
            # the sync plus PG_OVERHEAD bytes cover sync..crc.
            if len(buf) < n + PG_OVERHEAD:
                return 0
            got = (buf[n + 5] << 8) | buf[n + 6]
            # dst..payload is n + 4 bytes from buf[1] on, the span pg_frame_build hashed; the CRC follows.
            if pg_crc16(buf[1 : n + 5], n + 4) == got:
                self.frames += 1
                f.dst = buf[1]
                f.src = buf[2]
                f.type = buf[3]
                f.payload = bytes(buf[HEADER_LEN : HEADER_LEN + n])
                self.buf = []
                return 1
            self.crc_errors += 1
            self._drop_frame_start()


PG_WATCHDOG_US = 30000
PG_VALVE_RUN = 2

PG_CRC32_POLY = 0xEDB88320
PG_CRC32_INIT = 0xFFFFFFFF

PG_ERR_NONE = 0
PG_ERR_CRC = 1
PG_ERR_SEQUENCE = 2
PG_ERR_TIMEOUT = 3

PG_RX_VALID = "valid"
PG_RX_CRC = "crc"
PG_RX_SEQUENCE = "sequence"

BITS_PER_BYTE = 8

PG_CONN_IO_A = 0x51A00001
PG_CONN_IO_B = 0x51A00002
PG_CONN_A_IO = 0x51A00011
PG_CONN_B_IO = 0x51A00012
PG_CONN_IO2_A = 0x52A00001
PG_CONN_AB = 0x51A000AB
PG_CONN_BA = 0x51A000BA


def _crc32_bytes(crc: int, data: bytes | bytearray) -> int:
    for byte in data:
        crc ^= byte
        for _ in range(BITS_PER_BYTE):
            low = (crc & 1) != 0
            crc >>= 1
            if low:
                crc ^= PG_CRC32_POLY
    return crc


def pg_crc32_conn(conn_id: int, data: bytes | bytearray, length: int | None = None) -> int:
    """IEEE CRC-32 over conn_id (u32 LE) || data. Plain "123456789" (no id) is 0xCBF43926."""
    body = bytes(data) if length is None else bytes(data[:length])
    crc = _crc32_bytes(PG_CRC32_INIT, conn_id.to_bytes(4, "little") + body)
    return crc ^ PG_CRC32_INIT


def _crc_ok(buf: bytes, conn_id: int) -> bool:
    if len(buf) < 4:
        return False
    return pg_crc32_conn(conn_id, buf, len(buf) - 4) == get32(buf, len(buf) - 4)


def input_pack(inp: dict[str, int], conn_id: int) -> bytes:
    out = bytearray(PG_INPUT_LEN)
    put16(out, 0, inp["seq"])
    put16(out, 2, inp["inputs"])
    out[4] = inp["io_status"]
    put32(out, 5, pg_crc32_conn(conn_id, out, PG_INPUT_LEN - 4))
    return bytes(out)


def output_pack(pdu: dict[str, int], conn_id: int) -> bytes:
    out = bytearray(PG_OUTPUT_LEN)
    put16(out, 0, pdu["seq"])
    out[2] = pdu["outputs"]
    out[3] = pdu["ch_status"]
    put32(out, 4, pg_crc32_conn(conn_id, out, PG_OUTPUT_LEN - 4))
    return bytes(out)


def xstate_pack(xs: dict[str, int], conn_id: int) -> bytes:
    out = bytearray(PG_XSTATE_LEN)
    put16(out, 0, xs["seq"])
    put16(out, 2, xs["inputs"])
    out[4] = xs["state"]
    out[5] = xs["outputs"]
    put16(out, 6, xs["faults"])
    put32(out, 8, pg_crc32_conn(conn_id, out, PG_XSTATE_LEN - 4))
    return bytes(out)


def status_pack(st: dict[str, int], conn_id: int) -> bytes:
    out = bytearray(PG_STATUS_LEN)
    out[0] = st["state"]
    put16(out, 1, st["faults"])
    out[3] = st["last_comm_error"]
    put16(out, 4, st["comm_error_count"])
    out[6] = st["strokes"] & 0xFF  # the table calls strokes u16 but its 8 bytes leave it one
    put32(out, PG_STATUS_LEN - 4, pg_crc32_conn(conn_id, out, PG_STATUS_LEN - 4))
    return bytes(out)


def _unpack(buf: bytes, length: int, conn_id: int) -> bool:
    return len(buf) == length and _crc_ok(buf, conn_id)


def input_unpack(buf: bytes, conn_id: int) -> dict[str, int] | None:
    if not _unpack(buf, PG_INPUT_LEN, conn_id):
        return None
    return {"seq": get16(buf, 0), "inputs": get16(buf, 2), "io_status": buf[4]}


def output_unpack(buf: bytes, conn_id: int) -> dict[str, int] | None:
    if not _unpack(buf, PG_OUTPUT_LEN, conn_id):
        return None
    return {"seq": get16(buf, 0), "outputs": buf[2], "ch_status": buf[3]}


def xstate_unpack(buf: bytes, conn_id: int) -> dict[str, int] | None:
    if not _unpack(buf, PG_XSTATE_LEN, conn_id):
        return None
    return {"seq": get16(buf, 0), "inputs": get16(buf, 2), "state": buf[4], "outputs": buf[5], "faults": get16(buf, 6)}


def status_unpack(buf: bytes) -> dict[str, int] | None:
    """STATUS has no CRC-32 of its own (spec section 3), only the transport CRC behind it."""
    if len(buf) != PG_STATUS_LEN:
        return None
    return {
        "state": buf[0],
        "faults": get16(buf, 1),
        "last_comm_error": buf[3],
        "comm_error_count": get16(buf, 4),
        "strokes": buf[6],
    }


class Rx:
    """Receiver of one connection; a mirror of struct pg_rx."""

    __slots__ = ("conn_id", "synced", "expect", "last_valid_us", "timed_out", "valid_run", "errors")

    def __init__(self, conn_id: int, now_us: int = 0) -> None:
        self.conn_id = conn_id
        self.synced = False
        self.expect = 0
        self.last_valid_us = now_us
        self.timed_out = False
        self.valid_run = 0
        self.errors = [0, 0, 0, 0]

    def _fail(self, kind: int) -> None:
        self.errors[kind] += 1
        self.synced = False
        self.valid_run = 0

    def note_byte(self, now_us: int) -> None:
        self.poll_timeout(now_us)

    def accept(self, pdu: bytes, now_us: int) -> str:
        if len(pdu) not in (PG_INPUT_LEN, PG_OUTPUT_LEN, PG_XSTATE_LEN, PG_STATUS_LEN):
            self._fail(PG_ERR_CRC)
            return PG_RX_CRC
        if not _crc_ok(pdu, self.conn_id):
            self._fail(PG_ERR_CRC)
            return PG_RX_CRC
        seq = get16(pdu, 0)
        if self.synced and seq != self.expect:
            self._fail(PG_ERR_SEQUENCE)
            return PG_RX_SEQUENCE
        self.synced = True
        self.expect = (seq + 1) & 0xFFFF
        self.last_valid_us = now_us
        self.timed_out = False
        if self.valid_run < PG_VALVE_RUN:
            self.valid_run += 1
        return PG_RX_VALID

    def poll_timeout(self, now_us: int) -> bool:
        since = (now_us - self.last_valid_us) & 0xFFFFFFFF
        if since >= 0x80000000:
            since -= 0x100000000
        if self.timed_out or since < PG_WATCHDOG_US:
            return False
        self._fail(PG_ERR_TIMEOUT)
        self.timed_out = True
        return True

    def reset(self, now_us: int) -> None:
        if self.poll_timeout(now_us):
            return
        self.errors[PG_ERR_NONE] += 1
        self.synced = False
        self.valid_run = 0

    def enabled(self) -> bool:
        return self.synced and not self.timed_out and self.valid_run >= PG_VALVE_RUN


TRAVEL_MM = 400.0
MUTE_GAP_MM = 6.0
STOP_MM = 10.0
TDC_MM = 1.0
BDC_MARGIN_MM = 0.0
BDC_MM = TRAVEL_MM - BDC_MARGIN_MM
DOWN_MM_S = 250.0
SLOW_MM_S = 10.0
UP_MM_S = 300.0
ACCEL_MM_S2 = 5000.0
VALVE_OPEN_US = 10000
VALVE_FLASH_US = 2000
VALVE_CLOSE_US = 15000
SPOOL_US = 2000
OSSD_US = 8000
DWELL_US = 200000

STEP_US = 1000
US_PER_S = 1000000.0
MM_PER_US = 1.0 / US_PER_S
BRAKE_MM = (DOWN_MM_S * DOWN_MM_S - SLOW_MM_S * SLOW_MM_S) / (2.0 * ACCEL_MM_S2) + DOWN_MM_S * (STEP_US / US_PER_S)

IN_ESTOP_1 = 0x0001
IN_ESTOP_2 = 0x0002
IN_OSSD_1 = 0x0004
IN_OSSD_2 = 0x0008
IN_TH_L_NO = 0x0010
IN_TH_L_NC = 0x0020
IN_TH_R_NO = 0x0040
IN_TH_R_NC = 0x0080
IN_RESET = 0x0100
IN_VALVE_A_CLOSED = 0x0200
IN_VALVE_B_CLOSED = 0x0400
IN_TDC = 0x0800
IN_MUTE_ZONE = 0x1000
IN_BDC = 0x2000


class Valve:
    __slots__ = ("cmd", "spool", "in_transit", "used", "transit_us")

    def __init__(self) -> None:
        self.cmd = 0
        self.spool = 0
        self.in_transit = False
        self.used = False
        self.transit_us = 0


def _valve_due(valve: Valve, dt_us: int) -> None:
    if valve.in_transit:
        valve.transit_us += dt_us


def _valve_settle(valve: Valve) -> bool:
    want = valve.cmd
    if want != 0:
        dead_us = VALVE_FLASH_US if valve.used else VALVE_OPEN_US
    else:
        dead_us = VALVE_CLOSE_US
    if not valve.in_transit or valve.transit_us <= dead_us:
        return False
    valve.spool = want
    valve.used = True
    valve.in_transit = False
    return True


def _valve_cmd(valve: Valve, on: bool) -> None:
    want = 1 if on else 0
    if valve.cmd == want:
        return
    valve.cmd = want
    valve.in_transit = True
    valve.transit_us = 0


def _approach(v: float, target: float, max_dv: float) -> float:
    if v < target:
        return v + max_dv if v + max_dv < target else target
    return v - max_dv if v - max_dv > target else target


class Contacts:
    __slots__ = ("estop", "hand_no", "hand_nc", "reset", "io_healthy")

    def __init__(self) -> None:
        self.estop = [True, True]
        self.hand_no = [False, False]
        self.hand_nc = [False, False]
        self.reset = False
        self.io_healthy = True


class Press:
    """The ram, its valves, the spool switches and the light curtain; a mirror of struct pg_press."""

    __slots__ = (
        "p",
        "v",
        "down",
        "up",
        "spool_bits",
        "spool_us",
        "broken",
        "ossd",
        "ossd_us",
        "responding",
        "bdc_us",
    )

    def __init__(self) -> None:
        self.p = 0.0
        self.v = 0.0
        self.down = [Valve(), Valve()]
        self.up = Valve()
        self.spool_bits = IN_VALVE_A_CLOSED | IN_VALVE_B_CLOSED
        self.spool_us = [SPOOL_US, SPOOL_US]
        self.broken = False
        self.ossd = 3
        self.ossd_us = 0
        self.responding = False
        self.bdc_us = 0

    def down_cmd(self, ch: int, on: bool) -> None:
        _valve_cmd(self.down[ch], on)

    def up_cmd(self, on: bool) -> None:
        _valve_cmd(self.up, on)

    def curtain(self, broken: bool) -> None:
        self.broken = broken
        if broken and self.ossd != 0:
            self.ossd_us = 0

    def step(self) -> None:
        dt = STEP_US
        max_dv = ACCEL_MM_S2 * (dt / US_PER_S)
        if self.broken and self.ossd != 0:
            self.ossd_us += dt
            if self.ossd_us >= OSSD_US:
                self.ossd = 0
                self.responding = False
        elif not self.broken:
            self.responding = True
            if self.ossd_us >= OSSD_US:
                self.ossd = 3
                self.responding = False
            elif self.ossd_us > 0:
                self.ossd_us += dt
        _valve_due(self.down[0], dt)
        _valve_due(self.down[1], dt)
        _valve_due(self.up, dt)
        for ch in range(2):
            if _valve_settle(self.down[ch]):
                self.spool_us[ch] = dt
            elif self.spool_us[ch] > 0:
                self.spool_us[ch] += dt
        _valve_settle(self.up)
        self.spool_bits = 0
        if self.spool_us[0] >= SPOOL_US and self.down[0].spool == 0:
            self.spool_bits |= IN_VALVE_A_CLOSED
        if self.spool_us[1] >= SPOOL_US and self.down[1].spool == 0:
            self.spool_bits |= IN_VALVE_B_CLOSED
        down = self.down[0].spool != 0 and self.down[1].spool != 0
        target = 0.0
        if down:
            target = DOWN_MM_S if TRAVEL_MM - self.p > MUTE_GAP_MM + BRAKE_MM else SLOW_MM_S
        elif self.up.spool != 0 and self.p > 0.0:
            target = -UP_MM_S
        v_old = self.v
        self.v = _approach(self.v, target, max_dv)
        self.p += (v_old + self.v) * 0.5 * STEP_US * MM_PER_US
        if self.p < 0.0:
            self.p = 0.0
            self.v = max(self.v, 0.0)
        if self.p > TRAVEL_MM:
            self.p = TRAVEL_MM
            self.v = min(self.v, 0.0)
        self.bdc_us = self.bdc_us + dt if self.p >= BDC_MM and self.v == 0.0 else 0

    def inputs(self, c: Contacts) -> int:
        w = 0
        if c.estop[0]:
            w |= IN_ESTOP_1
        if c.estop[1]:
            w |= IN_ESTOP_2
        w |= (self.ossd & 3) * IN_OSSD_1  # OSSD_1 in bit 2, OSSD_2 in bit 3 (pg_press.c)
        if c.hand_no[0]:
            w |= IN_TH_L_NO
        if c.hand_nc[0]:
            w |= IN_TH_L_NC
        if c.hand_no[1]:
            w |= IN_TH_R_NO
        if c.hand_nc[1]:
            w |= IN_TH_R_NC
        if c.reset:
            w |= IN_RESET
        w |= self.spool_bits
        if self.p < TDC_MM:
            w |= IN_TDC
        if TRAVEL_MM - self.p <= MUTE_GAP_MM:
            w |= IN_MUTE_ZONE
        if self.p >= BDC_MM:
            w |= IN_BDC
        return w


# ---- operator and input faults (pg_operator.c, ps-03a) --------------------------------------

OP_O1, OP_O2, OP_O3, OP_O4 = 1, 2, 3, 4
OP_O5, OP_O6, OP_O7, OP_O8 = 5, 6, 7, 8
OP_E1, OP_E2, OP_E3 = 9, 10, 11
OP_AUTO, OP_O9, OP_D1, OP_D2, OP_A1, OP_RESET, OP_C1 = 12, 13, 14, 15, 16, 17, 18
OP_O1_RETURN = 19
OP_IDS = ("O1", "O2", "O3", "O4", "O5", "O6", "O7", "O8", "E1", "E2", "E3",
          "O9", "D1", "D2", "A1", "R1")
OP_ID_NUM = {"O1": 1, "O2": 2, "O3": 3, "O4": 4, "O5": 5, "O6": 6, "O7": 7, "O8": 8,
             "E1": 9, "E2": 10, "E3": 11, "O9": 13, "D1": 14, "D2": 15, "A1": 16,
             "R1": 17, "C1": 18}
MAX_EVENTS = 48  # PG_OP_MAX_EVENTS, the pending overlay queue's length too
OP_NAMES = {OP_ID_NUM[n]: n for n in OP_ID_NUM}
OP_NAMES[OP_O1_RETURN] = "O1"

CONTACT_MS = 3
MAX_APART_MS = 120
RESET_MS = 300
O2_TRAVEL_MS = 125
O2_STAY_MS = 2000
RESTART_GAP_MS = 50
O5_APART_MS = 600
O6_LEAD_MS = 1500
O6_PRESS_MS = 150
O6_GAP_MS = 200
O7_HOLD_MS = 400
O8_ESTOP_MS = 300
O8_HANDS_MS = 200
O8_RESET_MS = 1000
O8_TRY_MS = 600
R1_TRY = 0x8000
R1_TRY_GAP_MS = 200
O8_RESTART_MS = 200
CURTAIN_MS = 200
E_LEAD_MS = 50
E_HOLD_MS = 500
E_HANDS_MS = 200
E_OPEN_MS = 100
E_TRY_MS = 250
STROKE_MAX_MS = 3600
SKIP_WINDOW_MS = 3000
HOLD_MAX_MS = 1000
CYCLE_MS = 4500
READY_SETTLE_MS = 100
OVERLAY_IDS = (OP_O2, OP_O3, OP_O4, OP_O7, OP_O8, OP_E1, OP_E2, OP_E3, OP_D1, OP_D2, OP_A1, OP_RESET)


def _op_rng_next(state: int) -> tuple[int, int]:
    state = (state * 1103515245 + 12345) & 0xFFFFFFFF
    return state, (state >> 16) & 0x7FFF


class OpEvent:
    __slots__ = ("t_ms", "id", "apart_ms", "seed")

    def __init__(self, t_ms: int, id_: int, apart_ms: int = 0, seed: int = 0) -> None:
        self.t_ms = t_ms
        self.id = id_
        self.apart_ms = apart_ms
        self.seed = seed


class Faults:
    __slots__ = ("stuck_on", "stuck_off")

    def __init__(self) -> None:
        self.stuck_on = 0
        self.stuck_off = 0


def pg_op_apply(inputs: int, f: Faults) -> int:
    return ((inputs & ~f.stuck_off) | f.stuck_on) & 0xFFFF


def op_load_table(words: list[int]) -> list[OpEvent]:
    """Decode the operator table (pg_op_table.h): word 0 count, then t_ms, id << 16 | param."""
    out: list[OpEvent] = []
    if not words:
        return out
    count = min(words[0], 48)
    for i in range(count):
        if 2 + 2 * i + 1 >= len(words):
            break
        w = words[2 + 2 * i]
        id_ = (w >> 16) & 0xFFFF
        param = w & 0xFFFF
        if id_ in (OP_O1, OP_O1_RETURN):
            apart, seed = param & 0xFF, (param >> 8) & 0xFF
        else:
            apart, seed = param, 0
        out.append(OpEvent(words[1 + 2 * i], id_, apart, seed))
    return out


PHASE_IDLE, PHASE_APART, PHASE_HOLD, PHASE_O2_HAND, PHASE_O2_RESET = 0, 1, 2, 3, 4


class Overlay:
    __slots__ = (
        "active", "id", "t0", "t_aux", "t_break", "step", "hand_announced", "reset_on",
        "reset_plan", "reset_hold", "t_reset", "duration_ms",
    )

    def __init__(self) -> None:
        self.active = False
        self.id = 0
        self.t0 = 0
        self.t_aux = 0
        self.t_break = 0
        self.step = 0
        self.hand_announced = False
        self.reset_on = False
        self.reset_plan = 3
        self.reset_hold = 0
        self.t_reset = 0
        self.duration_ms = 0


class Operator:
    """Mirror of struct pg_op and pg_op_step()."""

    def __init__(self, events: list[OpEvent] | None = None) -> None:
        self.events = sorted(events or [], key=lambda e: e.t_ms)
        self.n = len(self.events)
        self.next = 0
        self.pending: list[tuple[int, int, int]] = []  # (t0, id, duration) waiting overlay
        self.phase = PHASE_IDLE
        self.id = 0
        self.t0 = 0
        self.t_aux = 0
        self.t_hand = 0
        self.apart = 0
        self.seed = 0
        self.hold_ms = 0
        self.stage_apart = 0
        self.seq_step = 0
        self.left_first = False
        self.estop_open = False
        self.reset_on = False
        self.reset_plan = 3
        self.reset_hold = 0
        self.t_reset = 0
        self.left_down = False
        self.right_down = False
        self.left_phase = False
        self.right_phase = False
        self.left_pressed = False
        self.right_pressed = False
        self.curtain = False
        self.curtain_seq = False
        self.force_on = 0
        self.force_off = 0
        self.ov = Overlay()
        self.ov.hand_announced = False
        self.cycle = not any(e.id == OP_O1 for e in self.events) and any(
            e.id in (OP_E1, OP_E2, OP_E3) for e in self.events
        )
        self.cycle_next = 1500
        self.faults = Faults()
        self.lines: list[tuple[int, str]] = []
        self.now = 0
        self.ready_track = False
        self.ready_since_ms = 0
        self.a1_done_track = False
        self.a1_done_ms = 0

    def _emit(self, t_ms: int, text: str) -> None:
        self.lines.append((t_ms, text))

    def _hands_release(self) -> None:
        self.left_down = self.right_down = False
        self.left_phase = self.right_phase = False
        self.left_pressed = self.right_pressed = False

    def _hands_press(self) -> None:
        self.left_down = self.right_down = False
        self.left_phase = self.right_phase = True
        self.left_pressed = self.right_pressed = True

    def _episode_begin(self, id_: int, t_ms: int) -> None:
        self.id = id_
        self.t0 = t_ms
        self.t_aux = t_ms
        self.t_hand = 0
        self.seq_step = 0
        self.reset_on = False
        self.reset_plan = 3
        self.reset_hold = 0
        self.t_reset = 0
        self.hold_ms = 0
        self.estop_open = False
        self._hands_release()

    def _episode_done(self) -> None:
        self._hands_release()
        self.phase = PHASE_IDLE

    def _curtain_break(self, t_ms: int, id_: int) -> None:
        if not self.curtain:
            self.curtain = True
            self._emit(t_ms, f"curtain_break elem={OP_NAMES[id_]}")

    def _curtain_clear(self, t_ms: int) -> None:
        if self.curtain:
            self.curtain = False
            self._emit(t_ms, "curtain_clear")

    def _start_reset(self, at_ms: int, hold_ms: int) -> None:
        self.t_reset = at_ms
        self.reset_plan = 0
        self.reset_hold = hold_ms
        self.reset_on = False

    def _reset_advance(self, t_ms: int) -> bool:
        if self.reset_plan == 0 and t_ms >= self.t_reset:
            self.reset_on = True
            self.reset_plan = 1
            self._emit(t_ms, "reset")
        if self.reset_plan == 1 and t_ms >= self.t_reset + self.reset_hold:
            self.reset_on = False
            self.reset_plan = 2
            return True
        return False

    def _hand_drive(self, left: bool, down: bool, since_down: int, pressed: bool) -> None:
        no_closed = down and pressed and since_down >= CONTACT_MS
        if left:
            self.left_down = down and not no_closed
            self.left_phase = no_closed
            self.left_pressed = no_closed
        else:
            self.right_down = down and not no_closed
            self.right_phase = no_closed
            self.right_pressed = no_closed

    def _start_two_hand(self, id_: int, t_ms: int, apart: int, hold_ms: int) -> None:
        state = (self.seed * 2654435761 + self.n + id_) & 0xFFFFFFFF
        state, r = _op_rng_next(state)
        left_first = (r & 1) == 0
        apart = min(apart, O5_APART_MS)
        self._episode_begin(id_, t_ms)
        self.apart = apart
        self.left_first = left_first
        self.hold_ms = hold_ms
        self.phase = PHASE_APART
        self._emit(t_ms, f"two_hand elem={OP_NAMES[id_]} state=start apart_ms={apart}")

    def _two_hand_drive(self, t_ms: int) -> bool:
        dt = t_ms - self.t0
        first_left = self.left_first
        second_up = dt >= self.apart
        second_go = self.hold_ms != 0 and dt >= self.hold_ms
        first_go = self.hold_ms != 0 and dt >= self.hold_ms + CONTACT_MS
        if self.phase == PHASE_APART and second_up:
            self.phase = PHASE_HOLD
        if first_left:
            self._hand_drive(True, not first_go, dt, True)
            self._hand_drive(False, second_up and not second_go, dt - self.apart if second_up else 0, True)
        else:
            self._hand_drive(False, not first_go, dt, True)
            self._hand_drive(True, second_up and not second_go, dt - self.apart if second_up else 0, True)
        if self.hold_ms != 0 and dt >= self.hold_ms + CONTACT_MS:
            self._episode_done()
            return False
        return True

    def _o6_drive(self, t_ms: int) -> None:
        dt = t_ms - self.t0
        self._hand_drive(True, True, dt, True)
        if self.seq_step == 0:
            if dt >= O6_LEAD_MS:
                self.seq_step = 1
                self.t_aux = t_ms
        if self.seq_step == 0:
            self._hand_drive(False, False, 0, False)
        elif self.seq_step == 1:
            r = t_ms - self.t_aux
            self._hand_drive(False, True, r, True)
            if r >= O6_PRESS_MS:
                self.seq_step = 2
                self.t_aux = t_ms
        elif self.seq_step == 2:
            self._hand_drive(False, False, 0, False)
            if t_ms - self.t_aux >= O6_GAP_MS:
                self.seq_step = 3
                self.t_aux = t_ms
        elif self.seq_step == 3:
            self._hand_drive(False, True, t_ms - self.t_aux, True)
            if t_ms - self.t_aux >= O6_PRESS_MS:
                self.seq_step = 4
                self.t_aux = t_ms
        else:
            self._hand_drive(False, False, 0, False)
            self._hand_drive(True, t_ms < self.t_aux + CONTACT_MS, t_ms - self.t0, True)
            if t_ms >= self.t_aux + CONTACT_MS:
                self._episode_done()

    def _ov_reset_adv(self, t_ms: int) -> bool:
        ov = self.ov
        if ov.reset_plan == 0 and t_ms >= ov.t_reset:
            ov.reset_on = True
            ov.reset_plan = 1
            self._emit(t_ms, "reset")
        if ov.reset_plan == 1 and t_ms >= ov.t_reset + ov.reset_hold:
            ov.reset_on = False
            ov.reset_plan = 2
            return True
        return False

    def _o2_overlay(self, t_ms: int, pr: Press) -> None:
        ov = self.ov
        if ov.step == 0:
            if pr.v >= 0.0 and pr.p > TDC_MM and 60.0 <= pr.p <= 340.0:
                self.curtain_seq = True
                ov.t_break = t_ms
                self._curtain_break(t_ms, OP_O2)
                self.phase = PHASE_O2_HAND
                self.t0 = t_ms
                self.t_hand = t_ms + O2_TRAVEL_MS
                ov.step = 1
            elif pr.p >= BDC_MM - 1.0 or t_ms - ov.t0 > SKIP_WINDOW_MS:
                self._emit(t_ms, "op_skipped id=O2 why=no_closing_p_60_340")
                ov.active = False
            return
        if ov.step == 1:
            if not ov.hand_announced and t_ms >= self.t_hand:
                ov.hand_announced = True
                self._emit(t_ms, "hand_at_hazard elem=O2")
                self._hands_release()
                self._curtain_clear(t_ms)
            if t_ms >= self.t_hand + O2_STAY_MS:
                state = (self.seed * 2654435761 + self.t0) & 0xFFFFFFFF
                state, r = _op_rng_next(state)
                self.stage_apart = r % (MAX_APART_MS + 1)
                ov.t_reset = t_ms + CONTACT_MS
                ov.reset_plan = 0
                ov.reset_hold = RESET_MS
                ov.reset_on = False
                ov.step = 2
            return
        if ov.step == 2:
            if self._ov_reset_adv(t_ms):
                ov.step = 3
                ov.t_aux = t_ms
            return
        if ov.step == 3 and t_ms - ov.t_aux >= RESTART_GAP_MS:
            self._start_two_hand(OP_O2, t_ms, self.stage_apart, HOLD_MAX_MS)
            ov.active = False
            ov.hand_announced = False

    def _o7_overlay(self, t_ms: int, pr: Press) -> None:
        ov = self.ov
        if ov.step == 0:
            if pr.v >= 0.0 and pr.p > TDC_MM:
                ov.t_aux = t_ms
                self.phase = PHASE_IDLE
                self._hand_drive(True, True, CONTACT_MS, True)
                self._hand_drive(False, True, CONTACT_MS, True)
                self._start_reset(t_ms + O7_HOLD_MS, RESET_MS)
                ov.step = 1
            elif t_ms - ov.t0 > SKIP_WINDOW_MS:
                self._emit(t_ms, "op_skipped id=O7 why=no_closing_stroke")
                ov.active = False
            return
        self._hand_drive(True, False, 0, False)
        self._hand_drive(False, t_ms < ov.t_aux + O7_HOLD_MS, CONTACT_MS, True)
        self._reset_advance(t_ms)
        if self.reset_plan == 2 and t_ms >= self.t_reset + RESET_MS + CONTACT_MS:
            ov.active = False
            if self.phase == PHASE_IDLE:
                self._episode_done()

    def _o8_overlay(self, t_ms: int, pr: Press) -> None:
        ov = self.ov
        if ov.step == 0:
            if pr.v >= 0.0 and pr.p > TDC_MM:
                self.estop_open = True
                self.force_off |= IN_ESTOP_1 | IN_ESTOP_2
                self.phase = PHASE_IDLE
                ov.t_aux = t_ms
                self._start_reset(t_ms + O8_ESTOP_MS, O8_RESET_MS)
                ov.step = 1
            elif t_ms - ov.t0 > SKIP_WINDOW_MS:
                self._emit(t_ms, "op_skipped id=O8 why=no_closing_stroke")
                ov.active = False
            return
        if ov.step == 1 and t_ms - ov.t_aux == O8_HANDS_MS:
            self._hands_release()
        if ov.step == 1 and t_ms - ov.t_aux == O8_TRY_MS:
            self._hands_press()
            self._emit(t_ms, "locked_start elem=O8")
        if ov.step == 1 and t_ms - ov.t_aux == O8_TRY_MS + E_TRY_MS:
            self._hands_release()
        if self.estop_open and t_ms >= self.t_reset:
            self.estop_open = False
            self.force_off &= ~(IN_ESTOP_1 | IN_ESTOP_2) & 0xFFFF
        if ov.step == 1 and self._reset_advance(t_ms):
            ov.step = 2
            ov.t_aux = t_ms
        if ov.step == 2 and t_ms >= ov.t_aux + O8_RESTART_MS:
            self._start_two_hand(OP_O8, t_ms, 10, 0)
            ov.active = False

    def _e_overlay(self, t_ms: int) -> None:
        ov = self.ov
        name = OP_NAMES[ov.id]
        button = ov.id == OP_E2
        opens, stuck = {OP_E1: (IN_ESTOP_1, IN_ESTOP_2), OP_E2: (0, IN_TH_L_NC),
                        OP_E3: (IN_OSSD_1, IN_OSSD_2)}[ov.id]
        if t_ms - ov.t0 < E_LEAD_MS:
            return
        if ov.step == 0:
            ov.t_aux = t_ms
            ov.step = 1
            self.force_off |= opens
            self.force_on |= stuck
            bit = {OP_E1: "ESTOP_2", OP_E2: "TH_L_NC", OP_E3: "OSSD_2"}[ov.id]
            self._emit(t_ms, f"stuck bit={bit} state=on")
        el = t_ms - ov.t_aux
        if ov.step == 1:
            if button and el == E_HANDS_MS:
                self.phase = PHASE_IDLE
                self._hands_press()
            elif not button and el == E_HANDS_MS:
                self.phase = PHASE_IDLE
                self._hands_release()
            if el >= E_HOLD_MS:
                self.force_on &= ~stuck & 0xFFFF
                if button:
                    self.phase = PHASE_IDLE
                    self._hands_release()
                else:
                    self.force_off |= opens | stuck
                ov.t_aux = t_ms
                ov.step = 2
        elif ov.step == 2:
            if el >= E_OPEN_MS:
                self.force_off &= ~(opens | stuck) & 0xFFFF
                if button:
                    self._hand_drive(True, True, CONTACT_MS, True)
                ov.t_aux = t_ms
                ov.step = 3
        elif ov.step == 3:
            if button and el == E_OPEN_MS:
                self._hands_release()
            if el >= 2 * E_OPEN_MS:
                self._hands_press()
                self._emit(t_ms, f"locked_start elem={name}")
                ov.t_aux = t_ms
                ov.step = 4
        elif ov.step == 4:
            if el >= E_TRY_MS:
                self._hands_release()
                ov.t_reset = t_ms + E_OPEN_MS
                ov.reset_plan = 0
                ov.reset_hold = RESET_MS
                ov.step = 5
        elif ov.step == 5:
            if self._ov_reset_adv(t_ms):
                self._emit(t_ms, f"fault_reset elem={name}")
                ov.t_aux = t_ms
                ov.step = 6
        elif el >= RESTART_GAP_MS:
            if not button:
                self._start_two_hand(OP_O1, t_ms, 10, 0)
            ov.active = False

    def _curtain_overlay(self, t_ms: int, pr: Press) -> None:
        ov = self.ov
        if ov.step == 0:
            hit = (pr.v >= 0.0 and pr.p > TDC_MM and TRAVEL_MM - pr.p <= MUTE_GAP_MM) if ov.id == OP_O3 else pr.v < 0.0
            if hit:
                self.curtain_seq = True
                ov.t_break = t_ms
                self._curtain_break(t_ms, ov.id)
                ov.step = 1
            elif t_ms - ov.t0 > SKIP_WINDOW_MS:
                why = "no_mute_zone_closing" if ov.id == OP_O3 else "no_up_stroke"
                self._emit(t_ms, f"op_skipped id={OP_NAMES[ov.id]} why={why}")
                ov.active = False
            return
        if t_ms - ov.t_break >= CURTAIN_MS:
            self.curtain_seq = False
            self._curtain_clear(t_ms)
            ov.active = False

    def _disc_overlay(self, t_ms: int) -> None:
        ov = self.ov
        if ov.step == 0:
            self.force_off |= IN_OSSD_1
            ov.t_aux = t_ms
            ov.step = 1
            self._emit(t_ms, f"discrepancy elem={OP_NAMES[ov.id]} state=on ms={ov.duration_ms}")
        if t_ms - ov.t_aux >= ov.duration_ms:
            self.force_off &= ~IN_OSSD_1 & 0xFFFF
            ov.active = False
            self._emit(t_ms, f"discrepancy elem={OP_NAMES[ov.id]} state=off")

    def _tie_overlay(self, t_ms: int) -> None:
        ov = self.ov
        if ov.step == 0:
            self.left_down = self.right_down = False
            self.left_phase = self.right_phase = True
            self.left_pressed = self.right_pressed = True
            self._emit(t_ms, "two_hand elem=A1 state=start apart_ms=0")
            ov.t_aux = t_ms
            ov.step = 1
        elif ov.step == 1:
            if t_ms - ov.t_aux >= 300:
                self._hand_drive(False, False, 0, False)
                self._emit(t_ms, "tiedown elem=A1 state=released_right")
                ov.t_aux = t_ms
                ov.step = 2
        elif ov.step == 2:
            if t_ms - ov.t_aux >= 200:
                self._hand_drive(False, True, CONTACT_MS + 1, True)
                self._emit(t_ms, "tiedown elem=A1 state=repressed_right")
                ov.t_aux = t_ms
                ov.step = 3
        elif ov.step == 3:
            if t_ms - ov.t_aux >= 300:
                self._hands_release()
                self._emit(t_ms, "tiedown elem=A1 state=released")
                self._start_reset(t_ms, RESET_MS)
                ov.step = 4
        else:
            if self._reset_advance(t_ms):
                ov.active = False

    def _reset_overlay(self, t_ms: int) -> None:
        ov = self.ov
        if ov.step == 0:
            ov.t_reset = t_ms
            ov.reset_hold = ov.duration_ms & (R1_TRY - 1)
            ov.reset_plan = 0
            ov.step = 1
        if ov.step == 1 and self._ov_reset_adv(t_ms):
            ov.t_aux = t_ms
            ov.step = 2
            ov.active = (ov.duration_ms & R1_TRY) != 0
        if ov.active and ov.step == 2 and t_ms - ov.t_aux == R1_TRY_GAP_MS:
            self._hands_press()
            self._emit(t_ms, "locked_start elem=R1")
        if ov.active and ov.step == 2 and t_ms - ov.t_aux >= R1_TRY_GAP_MS + E_TRY_MS:
            self._hands_release()
            ov.active = False

    def _overlay_start_next(self) -> None:
        if self.ov.active or not self.pending:
            return
        t0, id_, dur = self.pending.pop(0)
        self.ov = Overlay()
        self.ov.active = True
        self.ov.id = id_
        self.ov.t0 = t0
        self.ov.duration_ms = dur
        self.ov.reset_plan = 3

    def _overlay_step(self, t_ms: int, pr: Press) -> None:
        ov = self.ov
        self._overlay_start_next()
        if not ov.active:
            return
        if ov.id == OP_O2:
            self._o2_overlay(t_ms, pr)
        elif ov.id in (OP_O3, OP_O4):
            self._curtain_overlay(t_ms, pr)
        elif ov.id == OP_O7:
            self._o7_overlay(t_ms, pr)
        elif ov.id == OP_O8:
            self._o8_overlay(t_ms, pr)
        elif ov.id in (OP_D1, OP_D2):
            self._disc_overlay(t_ms)
        elif ov.id == OP_A1:
            self._tie_overlay(t_ms)
        elif ov.id == OP_RESET:
            self._reset_overlay(t_ms)
        else:
            self._e_overlay(t_ms)
        self._overlay_start_next()

    def _hands_up(self) -> bool:
        return (not self.left_down and not self.right_down and
                not self.left_pressed and not self.right_pressed)

    def _op_ready(self, pr: Press) -> bool:
        return (self.phase == PHASE_IDLE and not self.ov.active and not self.pending and
                self._hands_up() and pr.p <= TDC_MM and pr.v == 0.0)

    def _anchored_ready(self, t_ms: int) -> bool:
        return self.ready_track and t_ms - self.ready_since_ms >= READY_SETTLE_MS

    def _after_a1_ready(self, pr: Press) -> bool:
        return (self.phase == PHASE_IDLE and not self.ov.active and not self.pending and
                self._hands_up() and not self.reset_on and pr.v == 0.0)

    def _event_take(self, t_ms: int, ev: OpEvent) -> None:
        self.seed = ev.seed
        if ev.id in (OP_O1, OP_O1_RETURN):
            self._start_two_hand(OP_O1, t_ms, ev.apart_ms, 0)
        elif ev.id == OP_O9:
            self._start_two_hand(OP_O9, t_ms, ev.apart_ms, 0)
        elif ev.id == OP_C1:
            self._start_two_hand(OP_C1, t_ms, ev.apart_ms, 0)
        elif ev.id == OP_O5:
            self._episode_begin(OP_O5, t_ms)
            self.left_first = (ev.apart_ms & 1) == 0
            self.apart = ev.apart_ms if ev.apart_ms != 0 else O5_APART_MS
            self.phase = PHASE_APART
            self._emit(t_ms, f"two_hand elem=O5 state=start apart_ms={self.apart}")
        elif ev.id == OP_O6:
            self._episode_begin(OP_O6, t_ms)
            self.phase = PHASE_HOLD
        else:
            if not self.ov.active:
                self.ov = Overlay()
                self.ov.active = True
                self.ov.id = ev.id
                self.ov.t0 = t_ms
                self.ov.duration_ms = ev.apart_ms
                self.ov.reset_plan = 3
            elif len(self.pending) < MAX_EVENTS:
                self.pending.append((t_ms, ev.id, ev.apart_ms))

    def _synthetic_o1(self, t_ms: int) -> None:
        state, a = _op_rng_next(self.seed)
        state, b = _op_rng_next(state)
        self.seed = state
        self._event_take(t_ms, OpEvent(t_ms, OP_O1, a % 121, b & 0xFF))

    def curtain_break_now(self) -> bool:
        on = self.curtain and self.curtain_seq
        self.curtain_seq = False
        return on

    def step(self, t_ms: int, pr: Press, c: Contacts, faults: Faults) -> None:
        self.now = t_ms
        if self.phase in (PHASE_APART, PHASE_HOLD):
            if self.id == OP_O6:
                self._o6_drive(t_ms)
            elif not self._two_hand_drive(t_ms):
                self.phase = PHASE_IDLE
            elif self.id == OP_O5 and self.phase == PHASE_HOLD and t_ms - self.t0 >= self.apart + HOLD_MAX_MS:
                self._hands_release()
                self.phase = PHASE_IDLE
            elif self.id in (OP_O1, OP_O8, OP_O9, OP_C1) and self.phase == PHASE_HOLD and self.hold_ms == 0 and (
                TRAVEL_MM - pr.p <= MUTE_GAP_MM or t_ms - self.t0 >= STROKE_MAX_MS
                or (t_ms - self.t0 >= self.apart + 200 and pr.p <= TDC_MM and pr.v == 0.0)
            ):
                self._hands_release()
                self.phase = PHASE_IDLE
        if self.phase in (PHASE_O2_HAND, PHASE_O2_RESET):
            if self.ov.active and self.ov.id == OP_O2:
                self._overlay_step(t_ms, pr)
            else:
                self._episode_done()
        else:
            self._overlay_step(t_ms, pr)
        if self._op_ready(pr):
            if not self.ready_track:
                self.ready_track = True
                self.ready_since_ms = t_ms
        else:
            self.ready_track = False
            self.ready_since_ms = 0
        if self._after_a1_ready(pr):
            if not self.a1_done_track:
                self.a1_done_track = True
                self.a1_done_ms = t_ms
        else:
            self.a1_done_track = False
            self.a1_done_ms = 0
        while self.next < self.n and t_ms >= self.events[self.next].t_ms:
            ev = self.events[self.next]
            take = True
            if ev.id in (OP_O9, OP_A1, OP_D1, OP_D2, OP_C1):
                take = self._anchored_ready(t_ms)
            elif ev.id == OP_O1_RETURN:
                take = self.a1_done_track and t_ms - self.a1_done_ms >= READY_SETTLE_MS
                if take and pr.p <= TDC_MM and pr.v == 0.0:
                    self._emit(t_ms, "op_skipped id=O1 why=already_at_tdc")
                    self.next += 1
                    continue
            if not take:
                break
            self.next += 1
            self._event_take(t_ms, ev)
        if self.cycle and self.phase == PHASE_IDLE and not self.ov.active and not self.pending and t_ms >= self.cycle_next:
            self._synthetic_o1(t_ms)
            self.cycle_next = t_ms + CYCLE_MS
        c.hand_no[0] = self.left_pressed and self.left_phase
        c.hand_nc[0] = self.left_down and not self.left_phase
        c.hand_no[1] = self.right_pressed and self.right_phase
        c.hand_nc[1] = self.right_down and not self.right_phase
        c.reset = self.reset_on or self.ov.reset_on
        faults.stuck_on = self.faults.stuck_on | self.force_on
        faults.stuck_off = self.faults.stuck_off | self.force_off


def op_trace(events: list[OpEvent], end_ms: int) -> str:
    """Mirror of pg_trace.c's op_trace_run(): press + operator + the small test controller.
    Prints one EVT line per callback line and a PLANT line every 100 ms."""
    pr = Press()
    c = Contacts()
    f = Faults()
    op = Operator(events)
    lines: list[str] = []
    phase = 0
    bdc_at = 0
    down_at = 0
    down = False
    up = False
    start = 0

    def rnd(x: float) -> int:
        return int(x - 0.5) if x < 0.0 else int(x + 0.5)

    for t in range(0, end_ms + 1):
        op.step(t, pr, c, f)
        pr.curtain(op.curtain_break_now())
        inb = pg_op_apply(pr.inputs(c), f)
        while start < len(op.lines) and op.lines[start][0] <= t:
            lines.append(f"EVT {op.lines[start][0]} {op.lines[start][1]}")
            start += 1
        estop = (inb & (IN_ESTOP_1 | IN_ESTOP_2)) != (IN_ESTOP_1 | IN_ESTOP_2)
        tdc = (inb & IN_TDC) != 0
        if estop:
            phase = 0
            down = False
            up = False
        elif phase == 0:
            if (inb & IN_TH_L_NO) or (inb & IN_TH_R_NO) or (inb & (IN_TH_L_NC | IN_TH_R_NC)):
                if down_at == 0:
                    down_at = t
            else:
                down_at = 0
            if (inb & IN_TH_L_NO) and (inb & IN_TH_R_NO) and not (inb & (IN_TH_L_NC | IN_TH_R_NC)) and (
                inb & (IN_OSSD_1 | IN_OSSD_2)
            ) == (IN_OSSD_1 | IN_OSSD_2) and down_at != 0 and t - down_at <= 500:
                if tdc:
                    phase = 1
                    down = True
                    up = False
                else:
                    phase = 4
                    up = True
                    down = False
                down_at = 0
        elif phase == 4:
            if tdc:
                if (inb & IN_TH_L_NO) and (inb & IN_TH_R_NO) and not (inb & (IN_TH_L_NC | IN_TH_R_NC)) and (
                    inb & (IN_OSSD_1 | IN_OSSD_2)
                ) == (IN_OSSD_1 | IN_OSSD_2):
                    phase = 1
                    down = True
                    up = False
                else:
                    phase = 0
                    up = False
        elif phase == 1:
            if inb & IN_BDC:
                phase = 2
                bdc_at = t
                down = False
            elif not ((inb & IN_OSSD_1) and (inb & IN_OSSD_2)) or not (inb & IN_TH_L_NO) or not (inb & IN_TH_R_NO):
                if not (inb & IN_MUTE_ZONE):
                    down = False
                    phase = 0
        elif phase == 2 and t - bdc_at >= DWELL_US // STEP_US:
            phase = 3
            up = True
        elif phase == 3 and tdc:
            phase = 0
            up = False
        pr.down_cmd(0, down)
        pr.down_cmd(1, down)
        pr.up_cmd(up)
        pr.step()
        if t % 100 == 0:
            lines.append(f"PLANT {t} {rnd(pr.p * 1000.0)} {rnd(pr.v * 1000.0)} {inb & 0xFFFF} {phase}")
    return "\n".join(lines) + "\n"


CONNS = 4
RUN_US = 2_000_000
PERIOD_US = 8_000
HOLD_AT_US = 16_000
OLD_US = 300_000  # how much older the insertion is than the current telegram
DELAY_US = 8_000
WATCHDOG_US = PG_WATCHDOG_US
TIMEOUT_AT_US = HOLD_AT_US + 2 * WATCHDOG_US
OPEN = 3  # the connection of the swap: its parser also handles the held telegram

# we run for t = first, first + PERIOD_US, ... past RUN_US. The script lives in sequence numbers
# (see pg_trace.c): each scenario damages the stream at a fixed period, and both sides take the
# numbers in the same order.
SCENARIOS = (
    ("clean", 0, 0),
    ("crc", 1, 1),
    ("seq_repeat", 1, 2),
    ("seq_swap", 1, 3),
    ("seq_drop", 1, 0),
    ("insert_old", 1, 1),
    ("insert_1s", 1, 1),
    ("masquerade", 1, 2),
    ("wrong_addr", 1, 0),
    ("timeout", 16_000, 3),
    ("benign_delay", 1, 2),
)

# conn_id, dst, src, type, len per connection; index 0..3
ROUTES = (
    (PG_CONN_IO_A, PG_ADDR_A, PG_ADDR_IO, PG_TYPE_INPUT, PG_INPUT_LEN),
    (PG_CONN_IO_B, PG_ADDR_B, PG_ADDR_IO, PG_TYPE_INPUT, PG_INPUT_LEN),
    (PG_CONN_A_IO, PG_ADDR_IO, PG_ADDR_A, PG_TYPE_OUTPUT, PG_OUTPUT_LEN),
    (PG_CONN_B_IO, PG_ADDR_IO, PG_ADDR_B, PG_TYPE_OUTPUT, PG_OUTPUT_LEN),
)


class Trace:
    def __init__(self) -> None:
        self.rx = [Rx(r[0]) for r in ROUTES]
        self.tx = [Parser(i) for i in range(CONNS + 1)]  # index CONNS is the swap's own line
        self.holding = False
        self.swap_pending = False
        self.swap_buf = b""
        self.next_seq = [1] * CONNS
        self.first = 1
        self.conn = 0

        self.out: list[str] = []

    def take(self, k: int) -> int:
        value = self.next_seq[k]
        self.next_seq[k] += 1
        return value

    def _payload(self, k: int, value: int, length: int | None = None) -> bytes:
        """The PDU of connection k whose sequence number is value (length overrides the route)."""
        conn, _dst, _src, _type, route_len = ROUTES[k]
        length = route_len if length is None else length
        buf = bytearray(length)
        put16(buf, 0, value & 0xFFFF)
        if length == PG_INPUT_LEN:
            put16(buf, 2, 0x0001)
            buf[4] = 1
        else:
            buf[2] = value % 4
            buf[3] = 1
        put32(buf, length - 4, pg_crc32_conn(conn, buf, length - 4))
        return bytes(buf)

    def _frame(self, k: int, payload: bytes) -> bytes:
        _conn, dst, src, type_, _length = ROUTES[k]
        return pg_frame_build(dst, src, type_, payload)

    def build(self, k: int, value: int) -> bytes:
        return self._frame(k, self._payload(k, value))

    def _feed(self, frame: Holder, now_us: int) -> None:
        for k in range(CONNS):
            if ROUTES[k][1] == frame.dst and ROUTES[k][2] == frame.src:
                verdict = self.rx[k].accept(frame.payload, now_us)
                self.out.append(f"rx={k} {verdict}")

    def emit(self, line: int, data: bytes, tx: int, t: int) -> None:
        for byte in data:
            frame = Holder()
            if not self.tx[line].feed(byte, frame):
                continue
            self.out.append(
                f"t={t} tx={tx} frame dst={frame.dst:02x} src={frame.src:02x} "
                f"type={frame.type:02x} len={len(frame.payload)} payload={frame.payload.hex()}"
            )
            self._feed(frame, t)

    def deliver(self, k: int, data: bytes, t: int) -> None:
        """A telegram reaches an open receiver, or waits in the hold."""
        if self.holding and k == self.conn:
            self.swap_buf = data
            return
        self.emit(k, data, k, t)

    def send(self, k: int, t: int) -> None:
        value = self.take(k)
        self.out.append(f"t={t} tx={k} send seq={value}")
        self.deliver(k, self.build(k, value), t)

    def run_crc(self, k: int, t: int) -> None:
        data = bytearray(self.build(k, self.take(k)))
        data[10] ^= 0x10
        crc = pg_crc16(data[1 : len(data) - 2])
        data[len(data) - 2] = (crc >> 8) & 0xFF
        data[len(data) - 1] = crc & 0xFF
        self.out.append(f"t={t} send_corrupt tx={k} seq={get16(data, 5)}")
        self.emit(k, bytes(data), k, t)

    def run_seq_repeat(self, k: int, t: int) -> None:
        value = self.next_seq[k] - 1
        self.out.append(f"t={t} send_repeat tx={k}")
        self.deliver(k, self.build(k, value), t)

    def run_seq_swap(self, k: int, t: int) -> None:
        value = self.take(k)
        self.swap_buf = self.build(k, value)
        self.swap_pending = True
        self.out.append(f"t={t} send_hold tx={k} seq={value}")
        later = self.take(k)
        self.out.append(f"t={t} tx={k} send seq={later}")
        self.deliver(k, self.build(k, later), t)

    def run_seq_drop(self, k: int, t: int) -> None:
        self.take(k)
        self.out.append(f"t={t} drop tx={k}")

    def run_insert_old(self, k: int, t: int) -> None:
        value = self.next_seq[k] - OLD_US // PERIOD_US
        self.out.append(f"t={t} send_insert tx={k} seq={value & 0xFFFF}")
        self.emit(k, self.build(k, value), k, t)

    def current_input(self, k: int, t: int, inputs: int) -> None:
        value = self.take(k)
        payload = bytearray(self._payload(k, value))
        put16(payload, 2, inputs)
        put32(payload, len(payload) - 4, pg_crc32_conn(ROUTES[k][0], payload, len(payload) - 4))
        self.out.append(f"t={t} tx={k} send seq={value}")
        self.emit(k, self._frame(k, bytes(payload)), k, t)

    def run_masquerade(self, k: int, t: int) -> None:
        payload = bytearray(self._payload(k, self.take(k)))
        put32(payload, len(payload) - 4, pg_crc32_conn(PG_CONN_IO2_A, payload, len(payload) - 4))
        self.out.append(f"t={t} send_masquerade tx={k}")
        self.emit(k, self._frame(k, bytes(payload)), k, t)

    def run_wrong_addr(self, k: int, t: int) -> None:
        conn, _dst, _src, _type, length = ROUTES[k]
        other = PG_CONN_IO_B if k == 0 else PG_CONN_IO_A
        payload = bytearray(self._payload(k, self.take(k)))
        put32(payload, length - 4, pg_crc32_conn(other, payload, length - 4))
        self.out.append(f"t={t} send_wrong_addr tx={k}")
        self.emit(k, self._frame(k, bytes(payload)), k, t)

    def run_timeout(self, k: int, t: int) -> None:
        if t == HOLD_AT_US:
            self.out.append(f"t={t} hold tx={k}")
            self.send(k, t)
            self.holding = True
            return
        if self.holding:
            if t >= TIMEOUT_AT_US:
                self.holding = False
                self.out.append(f"t={t} release tx={k}")
                # the telegram the last periods dropped was never sent, so it is taken now
                self.emit(k, self.build(k, self.take(k)), k, t)
            else:
                self.out.append(f"t={t} drop tx={k}")
            return
        self.send(k, t)

    def run_benign_delay(self, k: int, t: int) -> None:
        value = self.take(k)
        self.out.append(f"t={t} send_delayed tx={k}")
        self.deliver(k, self.build(k, value), t + DELAY_US)

    def cmd(self, name: str, conn: int, k: int, t: int) -> None:
        hit = t == self.first and k == conn
        later = t == self.first + PERIOD_US and k == conn
        if name == "crc" and hit:
            self.run_crc(k, t)
        elif name == "seq_repeat" and hit:
            self.send(k, t)
            self.run_seq_repeat(k, t)
        elif name == "seq_swap" and later:
            self.run_seq_swap(k, t)
        elif name == "seq_drop" and later:
            self.run_seq_drop(k, t)
        elif name == "insert_old" and hit:
            # the old copy arrives after the current one: the receiver sees a number behind it
            self.current_input(k, t, 0x0001)
            self.run_insert_old(k, t)
        elif name == "insert_1s" and hit:
            # 1 s means three closed rounds of the number space ran by: the current input, the
            # insertion, then the current input again
            self.current_input(k, t, 0x0001)
            self.run_insert_old(k, t)
            self.current_input(k, t, 0x0002)
        elif name == "masquerade" and hit:
            self.run_masquerade(k, t)
        elif name == "wrong_addr" and hit:
            self.run_wrong_addr(k, t)
        elif name == "timeout" and k == conn:
            self.run_timeout(k, t)
        elif name == "benign_delay" and hit:
            self.run_benign_delay(k, t)
        else:
            self.send(k, t)

    def finish(self, t: int) -> None:
        for k in range(CONNS):
            if self.rx[k].poll_timeout(t):
                self.out.append(f"t={t} rx={k} timeout")

    def scenario(self, name: str, first: int, conn: int) -> list[str]:
        if first == 0:
            first = 1
        self.first = first
        self.conn = conn
        self.next_seq = [1] * CONNS
        t = first
        # one period past RUN_US, so a telegram the last periods delay lands on time
        while t <= RUN_US + PERIOD_US:
            for k in range(CONNS):
                self.cmd(name, conn, k, t)
            if self.swap_pending:
                self.swap_pending = False
                self.emit(CONNS, self.swap_buf, OPEN, t)
            self.finish(t)
            t += PERIOD_US
        return self.out


def trace() -> str:
    """The whole trace: one line per event, every scenario behind its `== name` line."""
    lines: list[str] = []
    for name, first, conn in SCENARIOS:
        lines.append(f"== {name}")
        lines.extend(Trace().scenario(name, first, conn))
    return "\n".join(lines) + "\n"


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "trace":
        sys.stdout.write(trace())
        return 0
    check = b"123456789"
    crc16_want = 0x29B1
    crc32_want = 0x22896B0A  # "123456789" behind id 0
    crc16_got = pg_crc16(check)
    crc32_got = pg_crc32_conn(0, check)
    print(f"crc16(\"123456789\") = 0x{crc16_got:04X} (want 0x{crc16_want:04X})")
    print(f"crc32(id 0 + \"123456789\") = 0x{crc32_got:08X} (want 0x{crc32_want:08X})")
    return 0 if crc16_got == crc16_want and crc32_got == crc32_want else 1


if __name__ == "__main__":
    raise SystemExit(main())
