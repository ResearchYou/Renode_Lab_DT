#!/usr/bin/env python3
"""Python reference for ISO 15765-2 (normal addressing, 8-byte frames) and the VanGate
UDS diagnostics constants/key function.  Mirrors trusted/common/vg_isotp.c and
reference/gw/gw_uds.c."""

from __future__ import annotations

NRC_SERVICE_NOT_SUPPORTED = 0x11
NRC_SUBFUNCTION_NOT_SUPPORTED = 0x12
NRC_INCORRECT_LENGTH = 0x13
NRC_CONDITIONS_NOT_CORRECT = 0x22
NRC_REQUEST_OUT_OF_RANGE = 0x31
NRC_SECURITY_ACCESS_DENIED = 0x33
NRC_INVALID_KEY = 0x35
NRC_EXCEEDED_ATTEMPTS = 0x36
NRC_DELAY_NOT_EXPIRED = 0x37
NRC_SERVICE_NOT_SUPPORTED_IN_SESSION = 0x7F

VIN = "WGATEVAN000000001"
VIN_LEN = 17
SW_VERSION = "VG03"
SW_VERSION_LEN = 4
DID_VIN = 0xF190
DID_SW = 0xF195
DID_DROPS = 0xD001
DID_PATTERN = 0xD002
PATTERN_LEN = 115  # with the header 118 bytes: a first frame and 16 consecutive frames
DID_WRITE_OFFSET = 0xD010
S3_TIMEOUT_US = 5_000_000
SECURITY_DELAY_US = 2_000_000
STMIN_MS = 5
FC_BLOCK_SIZE = 0
FC_STMIN = 5

KEY_CONST = 0x5A3C96E1
MASK32 = 0xFFFFFFFF


def seed_key(seed: int) -> int:
    x = (((seed & MASK32) * 0x6B43A9B5) ^ 0x9E3779B9) & MASK32
    x ^= x >> 15
    return (x + KEY_CONST) & MASK32


def encode_sf(payload: bytes) -> bytes:
    if not 1 <= len(payload) <= 7:
        raise ValueError("single frame payload must be 1..7 bytes")
    return bytes([len(payload) & 0x0F]) + payload + bytes(7 - len(payload))


def encode_ff(payload: bytes) -> bytes:
    if not 8 <= len(payload) <= 4095:
        raise ValueError("first frame payload must be 8..4095 bytes")
    return bytes([0x10 | ((len(payload) >> 8) & 0x0F), len(payload) & 0xFF]) + payload[:6]


def encode_cf(seq: int, chunk: bytes) -> bytes:
    if not 0 <= seq <= 15:
        raise ValueError("consecutive frame sequence number must be 0..15")
    if len(chunk) > 7:
        raise ValueError("consecutive frame carries at most 7 bytes")
    return bytes([0x20 | (seq & 0x0F)]) + chunk + bytes(7 - len(chunk))


def encode_fc(block_size: int = FC_BLOCK_SIZE, stmin: int = FC_STMIN,
              flow_status: int = 0) -> bytes:
    return bytes([0x30 | (flow_status & 0x0F), block_size & 0xFF, stmin & 0xFF,
                  0, 0, 0, 0, 0])


def decode_frame(data: bytes | bytearray) -> dict:
    if len(data) < 8:
        data = bytes(data) + bytes(8 - len(data))
    pci = data[0] >> 4
    if pci == 0:
        ln = data[0] & 0x0F
        return {"type": "sf", "len": ln, "data": bytes(data[1:1 + ln]),
                "valid": 1 <= ln <= 7}
    if pci == 1:
        ln = ((data[0] & 0x0F) << 8) | data[1]
        return {"type": "ff", "len": ln, "data": bytes(data[2:8])
                if ln >= 8 else bytes(data[2:8]), "valid": 8 <= ln <= 4095}
    if pci == 2:
        return {"type": "cf", "sn": data[0] & 0x0F, "data": bytes(data[1:8]),
                "valid": True}
    if pci == 3:
        return {"type": "fc", "fs": data[0] & 0x0F, "block_size": data[1],
                "stmin": data[2], "valid": True}
    return {"type": "invalid", "valid": False}


def stmin_us(stmin: int) -> int:
    if stmin <= 0x7F:
        return stmin * 1000
    if 0xF1 <= stmin <= 0xF9:
        return (stmin - 0xF0) * 100
    return 1000


def segment(payload: bytes, block_size: int = 0) -> list[bytes]:
    """All frames of a complete transmission with the given block size (no FC waits)."""
    if len(payload) <= 7:
        return [encode_sf(payload)]
    frames = [encode_ff(payload)]
    seq = 1
    offset = 6
    sent_in_block = 0
    while offset < len(payload):
        chunk = payload[offset:offset + 7]
        frames.append(encode_cf(seq, chunk))
        offset += len(chunk)
        seq = (seq + 1) & 0x0F
        sent_in_block += 1
        if block_size and sent_in_block >= block_size and offset < len(payload):
            sent_in_block = 0
    return frames


class IsotpRx:
    """Reassembler for one message; feed() returns None while waiting, bytes when done."""

    def __init__(self, capacity: int = 4095) -> None:
        self.capacity = capacity
        self.total = 0
        self.got = 0
        self.next_sn = 1
        self.buf = bytearray()
        self.active = False
        self.fc_to_send: bytes | None = None

    def feed(self, data: bytes | bytearray, fc_bs: int = 0, fc_stmin: int = 0):
        dec = decode_frame(data)
        if not dec["valid"]:
            raise ValueError("invalid frame")
        if dec["type"] == "sf":
            payload = dec["data"]
            self.total = len(payload)
            self.got = self.total
            self.buf = bytearray(payload)
            self.active = False
            return bytes(payload)
        if dec["type"] == "ff":
            if dec["len"] > self.capacity:
                raise ValueError("message too long")
            self.total = dec["len"]
            self.buf = bytearray(dec["data"])
            self.got = len(self.buf)
            self.next_sn = 1
            self.active = True
            self.fc_to_send = encode_fc(fc_bs, fc_stmin)
            return None
        if dec["type"] == "cf":
            if not self.active or dec["sn"] != self.next_sn:
                raise ValueError("sequence error")
            self.next_sn = (self.next_sn + 1) & 0x0F
            remain = self.total - self.got
            self.buf.extend(dec["data"][:min(7, remain)])
            self.got = len(self.buf)
            if self.got >= self.total:
                self.active = False
                return bytes(self.buf[:self.total])
            return None
        raise ValueError("unexpected frame type")


class IsotpTx:
    """Segmenter mirroring vg_isotp_tx_*."""

    def __init__(self, payload: bytes) -> None:
        if not 1 <= len(payload) <= 4095:
            raise ValueError("payload length 1..4095")
        self.payload = bytes(payload)
        self.offset = 0
        self.next_sn = 1
        self.block_size = 0
        self.stmin = 0
        self.block_sent = 0
        self.waiting_fc = False
        self.done = False

    def next_frame(self) -> bytes | None:
        if self.done or self.waiting_fc:
            return None
        if len(self.payload) <= 7:
            self.done = True
            return encode_sf(self.payload)
        if self.offset == 0:
            self.offset = 6
            self.waiting_fc = True
            return encode_ff(self.payload)
        if self.offset >= len(self.payload):
            self.done = True
            return None
        chunk = self.payload[self.offset:self.offset + 7]
        frame = encode_cf(self.next_sn, chunk)
        self.next_sn = (self.next_sn + 1) & 0x0F
        self.offset += len(chunk)
        self.block_sent += 1
        if self.offset >= len(self.payload):
            self.done = True
        elif self.block_size and self.block_sent >= self.block_size:
            self.waiting_fc = True
            self.block_sent = 0
        return frame

    def feed_fc(self, data: bytes | bytearray) -> int:
        dec = decode_frame(data)
        if dec["type"] != "fc":
            raise ValueError("not a flow control frame")
        if dec["fs"] == 1:
            return 0
        if dec["fs"] == 2:
            self.done = True
            self.waiting_fc = False
            return -1
        if dec["fs"] != 0:
            raise ValueError("bad flow status")
        self.block_size = dec["block_size"]
        self.stmin = dec["stmin"]
        self.waiting_fc = False
        self.block_sent = 0
        return 1


class UdsServer:
    """Python mirror of reference/gw/gw_uds.c for test vector generation."""

    def __init__(self, run_seed: int = 1) -> None:
        self.run_seed = run_seed & MASK32
        self.rng = self.run_seed if self.run_seed else 0x9E3779B9
        self.session = 1
        self.unlocked = False
        self.seed_valid = False
        self.seed = 0
        self.attempts = 0
        self.delay_active = False
        self.delay_end_us = 0
        self.has_request = False
        self.last_request_us = 0
        self.write_offset = 0

    @staticmethod
    def _xorshift(state: int) -> int:
        state &= MASK32
        state ^= (state << 13) & MASK32
        state ^= state >> 17
        state ^= (state << 5) & MASK32
        return state & MASK32

    def tick(self, now_us: int) -> None:
        if self.delay_active and now_us >= self.delay_end_us:
            self.delay_active = False
            self.attempts = 0
            self.seed_valid = False
        if (self.has_request and self.session == 3 and now_us > self.last_request_us
                and now_us - self.last_request_us > S3_TIMEOUT_US):
            self.session = 1
            self.seed_valid = False

    def handle(self, now_us: int, req: bytes, drops: list[int] | None = None) -> bytes:
        self.tick(now_us)
        self.last_request_us = now_us
        self.has_request = True
        drops = drops or [0] * 12
        if not req:
            return b""
        sid = req[0]

        def nrc(code: int) -> bytes:
            return bytes([0x7F, sid, code])

        if sid == 0x10:
            if len(req) != 2:
                return nrc(NRC_INCORRECT_LENGTH)
            if req[1] not in (1, 3):
                return nrc(NRC_SUBFUNCTION_NOT_SUPPORTED)
            self.session = req[1]
            self.unlocked = False
            self.seed_valid = False
            return bytes([0x50, req[1]])
        if sid == 0x22:
            if len(req) != 3:
                return nrc(NRC_INCORRECT_LENGTH)
            did = (req[1] << 8) | req[2]
            if did == DID_VIN:
                return bytes([0x62, 0xF1, 0x90]) + VIN.encode()
            if did == DID_SW:
                return bytes([0x62, 0xF1, 0x95]) + SW_VERSION.encode()
            if did == DID_DROPS:
                out = bytearray([0x62, 0xD0, 0x01])
                for value in drops[:12]:
                    out.extend(int(value & MASK32).to_bytes(4, "big"))
                return bytes(out)
            if did == DID_PATTERN:
                return bytes([0x62, 0xD0, 0x02]) + bytes(range(PATTERN_LEN))
            return nrc(NRC_REQUEST_OUT_OF_RANGE)
        if sid == 0x27:
            if len(req) < 2:
                return nrc(NRC_INCORRECT_LENGTH)
            if req[1] == 0x01:
                if len(req) != 2:
                    return nrc(NRC_INCORRECT_LENGTH)
                if self.delay_active:
                    return nrc(NRC_DELAY_NOT_EXPIRED)
                self.rng = self._xorshift(self.rng)
                self.seed = self.rng
                self.seed_valid = True
                return bytes([0x67, 0x01]) + self.seed.to_bytes(4, "big")
            if req[1] == 0x02:
                if len(req) != 6:
                    return nrc(NRC_INCORRECT_LENGTH)
                if self.delay_active:
                    return nrc(NRC_DELAY_NOT_EXPIRED)
                if not self.seed_valid:
                    return nrc(NRC_CONDITIONS_NOT_CORRECT)
                sent = int.from_bytes(req[2:6], "big")
                if sent == seed_key(self.seed):
                    self.unlocked = True
                    self.seed_valid = False
                    self.attempts = 0
                    return bytes([0x67, 0x02])
                self.seed_valid = False
                self.attempts += 1
                if self.attempts >= 3:
                    self.delay_active = True
                    self.delay_end_us = now_us + SECURITY_DELAY_US
                    return nrc(NRC_EXCEEDED_ATTEMPTS)
                return nrc(NRC_INVALID_KEY)
            return nrc(NRC_SUBFUNCTION_NOT_SUPPORTED)
        if sid == 0x2E:
            if len(req) < 3:
                return nrc(NRC_INCORRECT_LENGTH)
            did = (req[1] << 8) | req[2]
            if self.session != 3:
                return nrc(NRC_SERVICE_NOT_SUPPORTED_IN_SESSION)
            if not self.unlocked:
                return nrc(NRC_SECURITY_ACCESS_DENIED)
            if did != DID_WRITE_OFFSET:
                return nrc(NRC_REQUEST_OUT_OF_RANGE)
            if len(req) != 5:
                return nrc(NRC_INCORRECT_LENGTH)
            self.write_offset = (req[3] << 8) | req[4]
            return bytes([0x6E, 0xD0, 0x10])
        return nrc(NRC_SERVICE_NOT_SUPPORTED)