"""The binary plan pages of the trusted nodes, as trusted/node/include/plan_page.h reads them."""
from __future__ import annotations

import struct
import zlib

from cs_plan import ORBIT_RATIO, T_ORBIT_MS, T_SUN_MS, Plan

MAGIC, VERSION, NODE_BUS, NODE_RADIO = 0x31505343, 2, 1, 2
ADDRESS = 0x60000000        # fsmcBank1 of the bus and the radio machine
CMD_MAX = 40
TRIGGERS = {"": 0, "soc_545": 1, "soc_550": 2, "after_refuse": 3, "cut1_replay": 4, "cut1_next": 5,
            "cut2_replay": 6, "cut2_next": 7}


def _page(node: int, payload: bytes) -> bytes:
    return struct.pack("<5I", MAGIC, VERSION, node, len(payload), zlib.crc32(payload)) + payload


def _event_time(plan: Plan, name: str) -> int:
    return next(e.t_ms for e in plan.events if e.name == name)


def bus_page(plan: Plan) -> bytes:
    decay_num = int(round((2.0 ** (-0.1 / plan.half_life)) * 1_000_000_000))
    return _page(NODE_BUS, struct.pack(
        "<6Ii13I", plan.seed, plan.level, plan.end_ms, int(round(plan.p_sun * 1_000_000)),
        int(round(plan.cap * 1000)), int(round(plan.load * 10000)), int(round(plan.bias * 1000)),
        int(round(plan.soc0 * 1000)), plan.t0_ms, int(round(plan.rate0 * 100)), decay_num,
        plan.phases["eps_ms"], plan.phases["orbit_ms"], plan.phases["adcs_ms"],
        _event_time(plan, "rate_script_2"), _event_time(plan, "adcs_gap"),
        T_SUN_MS, T_ORBIT_MS, ORBIT_RATIO, plan.l1_end_ms))


def radio_page(plan: Plan) -> bytes:
    if len(plan.commands) > CMD_MAX:
        raise ValueError(f"{len(plan.commands)} commands, the page holds {CMD_MAX}")
    commands = b"".join(
        struct.pack("<7I20s", TRIGGERS[c.trigger], c.time_ms, c.expect, c.cut, c.counter, c.opcode,
                    c.arg, bytes.fromhex(c.data)) for c in plan.commands)
    head = struct.pack("<4I", plan.seed, plan.level, plan.end_ms, len(plan.commands))
    return _page(NODE_RADIO, head + commands.ljust(CMD_MAX * 48, b"\0"))
