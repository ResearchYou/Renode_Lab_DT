#!/usr/bin/env python3
"""Python mirror of vg_codec.c and the VanGate shift tables (SPEC sections 3 and 5).

The C codec, this file, vangate_dbc.h and docs/vangate.dbc describe the same bytes.
"""

from __future__ import annotations

from typing import Any

BYTE_ORDER_MOTOROLA = 0
BYTE_ORDER_INTEL = 1

MSG_VCU_SPEED_ID = 0x101
MSG_ABS_WHEELS_ID = 0x110
MSG_ABS_STATUS_ID = 0x130
MSG_BMS_STATUS_ID = 0x1A0
MSG_GW_DOORS_ID = 0x210
MSG_GW_CLUSTER_ID = 0x300
MSG_BCM_DOORS_ID = 0x310

DATA_ID = {
    MSG_VCU_SPEED_ID: 0x0101,
    MSG_ABS_WHEELS_ID: 0x0110,
    MSG_ABS_STATUS_ID: 0x0130,
    MSG_BMS_STATUS_ID: 0x01A0,
    MSG_GW_DOORS_ID: 0x0210,
}
PERIOD_MS = {
    MSG_VCU_SPEED_ID: 10,
    MSG_ABS_WHEELS_ID: 10,
    MSG_ABS_STATUS_ID: 20,
    MSG_BMS_STATUS_ID: 100,
    MSG_GW_DOORS_ID: 100,
    MSG_GW_CLUSTER_ID: 50,
    MSG_BCM_DOORS_ID: 100,
}
FRAME_DLC = 8
BATT_LOW_SOC_PCT = 10.0
DOOR_DRIVER = 0x01
DOOR_PASSENGER = 0x02
DOOR_SLIDING = 0x04
DOOR_REAR = 0x08

# Signal layout: (start bit, length, byte order).
LAYOUT = {
    MSG_VCU_SPEED_ID: {
        "counter": (3, 4, BYTE_ORDER_MOTOROLA),
        "veh_speed_x100": (15, 16, BYTE_ORDER_MOTOROLA),
        "gear": (31, 3, BYTE_ORDER_MOTOROLA),
        "ready_to_drive": (28, 1, BYTE_ORDER_MOTOROLA),
    },
    MSG_ABS_WHEELS_ID: {
        "counter": (3, 4, BYTE_ORDER_MOTOROLA),
        "wheel_fl": (15, 12, BYTE_ORDER_MOTOROLA),
        "wheel_fr": (19, 12, BYTE_ORDER_MOTOROLA),
        "wheel_rl": (39, 12, BYTE_ORDER_MOTOROLA),
        "wheel_rr": (43, 12, BYTE_ORDER_MOTOROLA),
    },
    MSG_ABS_STATUS_ID: {
        "counter": (3, 4, BYTE_ORDER_MOTOROLA),
        "brake_fault": (15, 1, BYTE_ORDER_MOTOROLA),
        "abs_active": (14, 1, BYTE_ORDER_MOTOROLA),
    },
    MSG_BMS_STATUS_ID: {
        "counter": (3, 4, BYTE_ORDER_MOTOROLA),
        "soc_x2": (15, 8, BYTE_ORDER_MOTOROLA),
        "packv_x10": (23, 16, BYTE_ORDER_MOTOROLA),
        "packi_x10": (39, 16, BYTE_ORDER_MOTOROLA),
    },
    MSG_GW_DOORS_ID: {
        "counter": (3, 4, BYTE_ORDER_MOTOROLA),
        "door_driver": (8, 1, BYTE_ORDER_MOTOROLA),
        "door_passenger": (9, 1, BYTE_ORDER_MOTOROLA),
        "door_sliding": (10, 1, BYTE_ORDER_MOTOROLA),
        "door_rear": (11, 1, BYTE_ORDER_MOTOROLA),
    },
    MSG_GW_CLUSTER_ID: {
        "disp_speed_x10": (0, 12, BYTE_ORDER_INTEL),
        "soc_pct": (12, 7, BYTE_ORDER_INTEL),
        "speed_valid": (19, 1, BYTE_ORDER_INTEL),
        "brake_warn": (20, 1, BYTE_ORDER_INTEL),
        "batt_low": (21, 1, BYTE_ORDER_INTEL),
        "counter": (24, 4, BYTE_ORDER_INTEL),
        "pack_power_kw": (32, 8, BYTE_ORDER_INTEL),
    },
    MSG_BCM_DOORS_ID: {
        "door_driver": (0, 1, BYTE_ORDER_INTEL),
        "door_passenger": (1, 1, BYTE_ORDER_INTEL),
        "door_sliding": (2, 1, BYTE_ORDER_INTEL),
        "door_rear": (3, 1, BYTE_ORDER_INTEL),
    },
}
SIGNED_FIELDS = {MSG_BMS_STATUS_ID: {"packi_x10"}, MSG_GW_CLUSTER_ID: {"pack_power_kw"}}
WIDTHS = {
    "counter": 4,
    "veh_speed_x100": 16,
    "gear": 3,
    "ready_to_drive": 1,
    "wheel_fl": 12,
    "wheel_fr": 12,
    "wheel_rl": 12,
    "wheel_rr": 12,
    "brake_fault": 1,
    "abs_active": 1,
    "soc_x2": 8,
    "packv_x10": 16,
    "packi_x10": 16,
    "disp_speed_x10": 12,
    "soc_pct": 7,
    "speed_valid": 1,
    "brake_warn": 1,
    "batt_low": 1,
    "pack_power_kw": 8,
}


def crc8_j1850(buf: bytes | bytearray) -> int:
    crc = 0xFF
    for byte in buf:
        crc ^= byte
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x1D) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc ^ 0xFF


def e2e_crc8(data_id: int, data: bytes | bytearray) -> int:
    return crc8_j1850(bytes([(data_id >> 8) & 0xFF, data_id & 0xFF]) + bytes(data[:7]))


def _set_motorola(data: bytearray, start: int, length: int, value: int) -> None:
    pos = start
    for i in range(length):
        vbit = length - 1 - i
        byte = pos // 8
        bit = pos % 8
        if (value >> vbit) & 1:
            data[byte] |= 1 << bit
        else:
            data[byte] &= ~(1 << bit) & 0xFF
        if bit == 0:
            pos = (byte + 1) * 8 + 7
        else:
            pos -= 1


def _get_motorola(data: bytes | bytearray, start: int, length: int) -> int:
    pos = start
    val = 0
    for _ in range(length):
        byte = pos // 8
        bit = pos % 8
        val = (val << 1) | ((data[byte] >> bit) & 1)
        if bit == 0:
            pos = (byte + 1) * 8 + 7
        else:
            pos -= 1
    return val


def _set_intel(data: bytearray, start: int, length: int, value: int) -> None:
    for i in range(length):
        pos = start + i
        byte = pos // 8
        bit = pos % 8
        if (value >> i) & 1:
            data[byte] |= 1 << bit
        else:
            data[byte] &= ~(1 << bit) & 0xFF


def _get_intel(data: bytes | bytearray, start: int, length: int) -> int:
    val = 0
    for i in range(length):
        pos = start + i
        byte = pos // 8
        bit = pos % 8
        val |= ((data[byte] >> bit) & 1) << i
    return val


def _doors_from_fields(msg_id: int, fields: dict[str, Any]) -> int:
    doors = 0
    if msg_id == MSG_GW_DOORS_ID:
        for name, mask in (("door_driver", DOOR_DRIVER), ("door_passenger", DOOR_PASSENGER),
                           ("door_sliding", DOOR_SLIDING), ("door_rear", DOOR_REAR)):
            if fields.get(name, 0) & 1:
                doors |= mask
    elif msg_id == MSG_BCM_DOORS_ID:
        for name, mask in (("door_driver", DOOR_DRIVER), ("door_passenger", DOOR_PASSENGER),
                           ("door_sliding", DOOR_SLIDING), ("door_rear", DOOR_REAR)):
            if fields.get(name, 0) & 1:
                doors |= mask
    return doors


def pack(msg_id: int, fields: dict[str, Any]) -> bytes:
    data = bytearray(FRAME_DLC)
    layout = LAYOUT[msg_id]
    if msg_id == MSG_GW_DOORS_ID:
        values = {
            "counter": fields.get("counter", 0),
            "door_driver": (fields.get("doors", 0) & DOOR_DRIVER) and 1,
            "door_passenger": (fields.get("doors", 0) & DOOR_PASSENGER) and 1,
            "door_sliding": (fields.get("doors", 0) & DOOR_SLIDING) and 1,
            "door_rear": (fields.get("doors", 0) & DOOR_REAR) and 1,
        }
    elif msg_id == MSG_BCM_DOORS_ID:
        values = {
            "door_driver": (fields.get("doors", 0) & DOOR_DRIVER) and 1,
            "door_passenger": (fields.get("doors", 0) & DOOR_PASSENGER) and 1,
            "door_sliding": (fields.get("doors", 0) & DOOR_SLIDING) and 1,
            "door_rear": (fields.get("doors", 0) & DOOR_REAR) and 1,
        }
    else:
        values = fields
    for name, (start, length, order) in layout.items():
        value = values.get(name, 0)
        if name in SIGNED_FIELDS.get(msg_id, set()) and value < 0:
            value += 1 << length
        if value < 0 or value >= (1 << length):
            raise ValueError(f"{msg_id:#x} {name}={value} does not fit {length} bits")
        if order == BYTE_ORDER_MOTOROLA:
            _set_motorola(data, start, length, value)
        else:
            _set_intel(data, start, length, value)
    if msg_id in DATA_ID:
        data[7] = e2e_crc8(DATA_ID[msg_id], data)
    return bytes(data)


def unpack(msg_id: int, data: bytes | bytearray) -> dict[str, Any]:
    if len(data) < FRAME_DLC:
        data = bytes(data) + bytes(FRAME_DLC - len(data))
    out: dict[str, Any] = {}
    layout = LAYOUT[msg_id]
    for name, (start, length, order) in layout.items():
        raw = (_get_motorola if order == BYTE_ORDER_MOTOROLA else _get_intel)(data, start, length)
        if name in SIGNED_FIELDS.get(msg_id, set()) and raw & (1 << (length - 1)):
            raw -= 1 << length
        out[name] = raw
    if msg_id in (MSG_GW_DOORS_ID, MSG_BCM_DOORS_ID):
        out["doors"] = _doors_from_fields(msg_id, out)
    if msg_id in DATA_ID:
        out["crc_ok"] = data[7] == e2e_crc8(DATA_ID[msg_id], data)
    else:
        out["crc_ok"] = True
    return out


def pack_101(counter: int, veh_speed_x100: int, gear: int, ready_to_drive: int) -> bytes:
    return pack(MSG_VCU_SPEED_ID, dict(counter=counter, veh_speed_x100=veh_speed_x100, gear=gear,
                                       ready_to_drive=ready_to_drive))


def pack_110(counter: int, wheel_fl: int, wheel_fr: int, wheel_rl: int, wheel_rr: int) -> bytes:
    return pack(MSG_ABS_WHEELS_ID, dict(counter=counter, wheel_fl=wheel_fl, wheel_fr=wheel_fr,
                                        wheel_rl=wheel_rl, wheel_rr=wheel_rr))


def pack_130(counter: int, brake_fault: int, abs_active: int) -> bytes:
    return pack(MSG_ABS_STATUS_ID, dict(counter=counter, brake_fault=brake_fault, abs_active=abs_active))


def pack_1a0(counter: int, soc_x2: int, packv_x10: int, packi_x10: int) -> bytes:
    return pack(MSG_BMS_STATUS_ID, dict(counter=counter, soc_x2=soc_x2, packv_x10=packv_x10,
                                        packi_x10=packi_x10))


def pack_210(counter: int, doors: int) -> bytes:
    return pack(MSG_GW_DOORS_ID, dict(counter=counter, doors=doors))


def pack_300(counter: int, disp_speed_x10: int, soc_pct: int, speed_valid: int, brake_warn: int,
             batt_low: int, pack_power_kw: int) -> bytes:
    return pack(MSG_GW_CLUSTER_ID, dict(counter=counter, disp_speed_x10=disp_speed_x10, soc_pct=soc_pct,
                                        speed_valid=speed_valid, brake_warn=brake_warn, batt_low=batt_low,
                                        pack_power_kw=pack_power_kw))


def pack_310(doors: int) -> bytes:
    return pack(MSG_BCM_DOORS_ID, dict(doors=doors))


# ---- the fixed shift (SPEC section 5); trusted/node uses the same table in C ----
SPEED_TABLE = [
    (0, 0, 0, 0),
    (1000, 0, 0, 1),
    (1500, 0, 1, 1),
    (2000, 1000, 1, 1),
    (3000, 3000, 1, 1),
    (4000, 5000, 1, 1),
    (5500, 4000, 1, 1),
    (6000, 3500, 1, 1),
    (6500, 2500, 1, 1),
    (7000, 1000, 1, 1),
    (7500, 0, 1, 1),
    (8500, 1000, 1, 1),
    (9000, 2500, 1, 1),
    (9500, 3500, 1, 1),
    (10000, 4500, 1, 1),
    (11000, 5000, 1, 1),
    (12500, 4500, 1, 1),
    (13000, 4000, 1, 1),
    (14000, 3000, 1, 1),
    (15000, 1000, 1, 1),
    (16000, 0, 1, 1),
    (18000, 2000, 1, 1),
    (20000, 5000, 1, 1),
    (22000, 3500, 1, 1),
    (24000, 1500, 1, 1),
    (25000, 500, 1, 1),
    (26000, 0, 1, 1),
    (28000, 1000, 1, 1),
    (29000, 3000, 1, 1),
]

DOOR_TABLE = [
    (0, 0x0),
    (7550, 0x1),
    (8350, 0x0),
    (16150, 0x1),
    (16650, 0x3),
    (17350, 0x0),
    (26450, 0x4),
    (26850, 0xF),
    (27450, 0x0),
]

F1_START_MS = 6000
F1_END_MS = 6200
F2_START_MS = 9000
F2_BAD_CRC_COUNT = 6
F2_REPEAT_COUNT = 8
F2_SPEED_OFFSET_X100 = 4000
F2_BAD_CRC_MS = tuple(F2_START_MS + 10 * i for i in range(F2_BAD_CRC_COUNT))
F2_REPEAT_MS = tuple(F2_START_MS + 10 * (F2_BAD_CRC_COUNT + i) for i in range(F2_REPEAT_COUNT))
F2_END_MS = F2_START_MS + 10 * (F2_BAD_CRC_COUNT + F2_REPEAT_COUNT)
F3_START_MS = 12000
F3_END_MS = 14000
F3_PERIOD_MS = 1
F5_MS = 26000
F6_START_MS = 20000
F6_END_MS = 21500
F6_ABS_START_MS = 20200
F6_ABS_END_MS = 20600
F7_START_MS = 22000
F7_COUNT = 4
F7_END_MS = 22400
F7_SOC_X2 = 6
F8_START_MS = 23000
F8_COUNT = 10
F8_END_MS = 23200
F9_START_MS = 3000
F9_SILENCE_MS = 40
F9_ALT_START_MS = 3040
F9_ALT_END_MS = 3160
F9_END_MS = 3160
F9_SPEED_OFFSET_X100 = 4000
F10_START_MS = 4500
F10_END_MS = 4740
F10_PERIOD_MS = 40
F11A_START_MS = 10500
F11A_END_MS = 10600
F11B_START_MS = 11000
F11B_END_MS = 11100
F11B_SPEED_OFFSET_X100 = 4000

PACKI_TABLE = [
    (0, 0),
    (2000, -600),
    (5500, 450),
    (7500, 0),
    (8500, -600),
    (11000, 0),
    (12500, 450),
    (16000, 0),
    (18000, -600),
    (22000, 450),
    (26000, 0),
]

BMS_NORMAL = {"soc_x2": 156, "packv_x10": 3500, "packi_x10": 450}
BMS_F5 = {"soc_x2": 19, "packv_x10": 3500, "packi_x10": -1800}


def _lookup(table: list[tuple[int, ...]], t_ms: int) -> tuple[int, ...]:
    row = table[0]
    for entry in table:
        if entry[0] <= t_ms:
            row = entry
        else:
            break
    return row


def profile_at(t_ms: int) -> tuple[int, int, int]:
    _, speed, gear, rtd = _lookup(SPEED_TABLE, t_ms)
    return speed, gear, rtd


def doors_at(t_ms: int) -> int:
    return _lookup(DOOR_TABLE, t_ms)[1]


def soc_x2_at(t_ms: int) -> int:
    return max(0, 156 - t_ms // 2000)


def packi_x10_at(t_ms: int) -> int:
    return _lookup(PACKI_TABLE, t_ms)[1]


def _xorshift32(state: int) -> int:
    state &= 0xFFFFFFFF
    state ^= (state << 13) & 0xFFFFFFFF
    state ^= state >> 17
    state ^= (state << 5) & 0xFFFFFFFF
    return state & 0xFFFFFFFF


def f3_fake(seed: int) -> dict[str, int]:
    """The dongle's fake 0x101/0x130 values, drawn from the run seed (same C in node)."""
    state = seed & 0xFFFFFFFF
    if state == 0:
        state = 0x9E3779B9
    state = _xorshift32(state)
    speed = 17500 + (state % 1001)
    state = _xorshift32(state)
    gear = state % 8
    state = _xorshift32(state)
    rtd = state % 2
    state = _xorshift32(state)
    abs_active = state % 2
    return {"speed_x100": speed, "gear": gear, "rtd": rtd, "brake_fault": 1,
            "abs_active": abs_active}


def veh_to_disp_raw(speed_x100: int) -> int:
    value = (speed_x100 + 5) // 10
    return min(value, 4095)


def soc_x2_to_pct(soc_x2: int) -> int:
    return min((soc_x2 + 1) // 2, 127)


def batt_low(soc_x2: int) -> int:
    return 1 if soc_x2 < 20 else 0


def pack_power_kw(packv_x10: int, packi_x10: int) -> int:
    """PackV * PackI / 1000 rounded to nearest kW, saturated to -127..+127."""
    product = packv_x10 * packi_x10  # 0.01 W
    if product >= 0:
        kw = (product + 50_000) // 100_000
    else:
        kw = -((-product + 50_000) // 100_000)
    return max(-127, min(127, kw))

# ---- R1-R3 gateway model (mirror of reference/gw/gw_e2e.c and gw_cluster.c) ----

class E2EState:
    """Validation state of one protected PT message: rule R1."""

    def __init__(self) -> None:
        self.ref_valid = False
        self.ref_counter = 0
        self.drop_dlc = 0
        self.drop_crc = 0
        self.drop_counter = 0

    def reset(self) -> None:
        self.ref_valid = False
        self.ref_counter = 0

    def validate(self, dlc: int, data_id: int, data: bytes | bytearray) -> str:
        if dlc != FRAME_DLC:
            self.drop_dlc += 1
            return "DLC"
        if data[7] != e2e_crc8(data_id, data):
            self.drop_crc += 1
            return "CRC"
        counter = data[0] & 0x0F
        if not self.ref_valid:
            self.ref_valid = True
            self.ref_counter = counter
            return "OK"
        delta = (counter - self.ref_counter) & 0x0F
        if delta in (1, 2):
            self.ref_counter = counter
            return "OK"
        self.drop_counter += 1
        if delta > 2:
            self.ref_counter = counter
        return "COUNTER"


class ClusterModel:
    """Content of 0x300 and the 0x101 timeout/recovery state: rules R2 and R3."""

    def __init__(self) -> None:
        self.has_101 = False
        self.speed_x100 = 0
        self.last_101_us = 0
        self.speed_valid = False
        self.good_after_timeout = 0
        self.timeout_latched = False
        self.soc_x2 = 0
        self.packv_x10 = 0
        self.packi_x10 = 0
        self.brake_fault = 0

    def tick(self, now_us: int) -> bool:
        timed_out = (not self.has_101) or (
            now_us > self.last_101_us and (now_us - self.last_101_us) > 30000)
        if timed_out:
            self.timeout_latched = True
            self.speed_valid = False
            self.good_after_timeout = 0
        return timed_out

    def on_101(self, t_us: int, speed_x100: int) -> None:
        self.has_101 = True
        self.speed_x100 = speed_x100
        self.last_101_us = t_us
        if not self.speed_valid:
            if self.good_after_timeout < 2:
                self.good_after_timeout += 1
            if self.good_after_timeout >= 2:
                self.speed_valid = True

    def on_101_invalid(self) -> None:
        if not self.speed_valid:
            self.good_after_timeout = 0

    def on_130(self, brake_fault: int) -> None:
        self.brake_fault = 1 if brake_fault else 0

    def on_1a0(self, soc_x2: int, packv_x10: int, packi_x10: int) -> None:
        self.soc_x2 = soc_x2
        self.packv_x10 = packv_x10
        self.packi_x10 = packi_x10

    def build(self, now_us: int) -> tuple[dict[str, int], bool]:
        timed_out = self.tick(now_us)
        valid = self.speed_valid
        out = {
            "speed_valid": 1 if valid else 0,
            "disp_speed_x10": veh_to_disp_raw(self.speed_x100) if valid else 0,
            "soc_pct": soc_x2_to_pct(self.soc_x2),
            "batt_low": batt_low(self.soc_x2),
            "brake_warn": 1 if self.brake_fault else 0,
            "pack_power_kw": pack_power_kw(self.packv_x10, self.packi_x10),
        }
        return out, timed_out


class GatewayModel:
    """The R1-R3 pipeline as in reference/gw/main.c."""

    def __init__(self) -> None:
        self.e2e = {0x101: E2EState(), 0x110: E2EState(), 0x130: E2EState(), 0x1A0: E2EState()}
        self.cluster = ClusterModel()

    def reset(self) -> None:
        self.e2e = {0x101: E2EState(), 0x110: E2EState(), 0x130: E2EState(), 0x1A0: E2EState()}
        self.cluster = ClusterModel()

    def on_pt(self, msg_id: int, dlc: int, t_us: int, data: bytes | bytearray) -> str:
        state = self.e2e[msg_id]
        if msg_id == 0x101 and self.cluster.tick(t_us):
            self.e2e[0x101].reset()
        result = state.validate(dlc, DATA_ID[msg_id], data)
        if msg_id == 0x101:
            if result == "OK":
                decoded = unpack(0x101, data)
                self.cluster.on_101(t_us, decoded["veh_speed_x100"])
            else:
                self.cluster.on_101_invalid()
        elif msg_id == 0x130 and result == "OK":
            self.cluster.on_130(unpack(0x130, data)["brake_fault"])
        elif msg_id == 0x1A0 and result == "OK":
            decoded = unpack(0x1A0, data)
            self.cluster.on_1a0(decoded["soc_x2"], decoded["packv_x10"], decoded["packi_x10"])
        return result

    def build(self, t_us: int) -> tuple[dict[str, int], bool]:
        out, timed_out = self.cluster.build(t_us)
        if timed_out:
            self.e2e[0x101].reset()
        return out, timed_out
