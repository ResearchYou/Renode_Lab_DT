"""The binary plan pages of the four trusted nodes, as trusted/node/include/cg_page.h reads them.

All words are little endian.  A page is a 20 byte header (magic, version, role, payload length,
CRC-32 of the payload) and the payload of the role; docs/TRUSTED.md has the fields.
"""
from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from trusted.model.cg_plan import IP, MAC, MAP_SIZE, Op, Plan, Rule  # noqa: E402
from trusted.model.cg_plan import CLIENTS, EVENTS, PANEL, SCADA     # noqa: E402

MAGIC = 0x31504743            # "CGP1"
VERSION = 1
ADDRESS = 0x080C0000          # the last flash sector of 1 MiB parts, far above the trusted images
ROLES = {SCADA: 1, PANEL: 2, "fridge": 3, "rack": 4}
HEAD = struct.Struct("<5I")
CLIENT_HEAD = struct.Struct("<4I6s2x4s4s")      # seed level end_ms nops mac ip server
OP_HEAD = struct.Struct("<IHBB8H")              # t think op event n nbytes c0 c1 pause nresp timeout hold
DEVICE_HEAD = struct.Struct("<5I4HI")           # seed level end_ms unit nrules 4 bases map_size
RULE = struct.Struct("<HBBHHI2HB3x")            # n unit action pdu_len delay crc c0 c1 param


def _page(role: int, payload: bytes) -> bytes:
    return HEAD.pack(MAGIC, VERSION, role, len(payload), zlib.crc32(payload)) + payload


def _ip(text: str) -> bytes:
    return bytes(int(x) for x in text.split("."))


def client_page(plan: Plan, client: str) -> bytes:
    ops = plan.ops[client]
    body = bytearray(CLIENT_HEAD.pack(plan.seed, plan.level, plan.end_ms, len(ops),
                                      bytes.fromhex(MAC[client]), _ip(IP[client]), _ip(IP["gw"])))
    for op in ops:
        data = bytes.fromhex(op.data)
        n = op.adus[0].n if op.adus else 0
        body += OP_HEAD.pack(op.t_ms, op.think_ms, op.op, EVENTS.index(op.event), n, len(data),
                             op.cuts[0], op.cuts[1], op.pause_ms, op.nresp, op.timeout_ms, op.hold_ms)
        body += data + bytes(-len(data) % 4)
    return _page(ROLES[client], bytes(body))


def device_page(plan: Plan, device: str) -> bytes:
    unit = plan.unit_a if device == "fridge" else plan.unit_b
    rules = [r for r in plan.rules if r.unit in (0, unit)]
    body = bytearray(DEVICE_HEAD.pack(plan.seed, plan.level, plan.end_ms, unit, len(rules), plan.coil_base,
                                      plan.disc_base[unit], plan.hold_base[unit], plan.input_base[unit],
                                      MAP_SIZE))
    for r in rules:
        pdu = bytes.fromhex(r.pdu)
        body += RULE.pack(r.n, r.unit, r.action, len(pdu), r.delay_ms, zlib.crc32(pdu), r.cuts[0],
                          r.cuts[1], r.param)
    return _page(ROLES[device], bytes(body))


def pages(plan: Plan) -> dict[str, bytes]:
    out = {c: client_page(plan, c) for c in CLIENTS}
    out.update({d: device_page(plan, d) for d in ("fridge", "rack")})
    return out


# ------------------------------------------------------------------------------- reading them back
def parse(page: bytes) -> dict:
    """The fields of a page; raises ValueError on what the C reader refuses."""
    if len(page) < HEAD.size:
        raise ValueError("short page")
    magic, version, role, length, crc = HEAD.unpack_from(page)
    payload = page[HEAD.size:HEAD.size + length]
    if magic != MAGIC or version != VERSION:
        raise ValueError("magic or version")
    if len(payload) != length or zlib.crc32(payload) != crc:
        raise ValueError("length or CRC")
    if role in (ROLES[SCADA], ROLES[PANEL]):
        seed, level, end_ms, nops, mac, ip, server = CLIENT_HEAD.unpack_from(payload)
        at, ops = CLIENT_HEAD.size, []
        for _ in range(nops):
            f = OP_HEAD.unpack_from(payload, at)
            at += OP_HEAD.size
            data = payload[at:at + f[5]]
            at += f[5] + (-f[5] % 4)
            ops.append({"t_ms": f[0], "think_ms": f[1], "op": f[2], "event": EVENTS[f[3]], "n": f[4],
                        "data": data.hex(), "cuts": (f[6], f[7]), "pause_ms": f[8], "nresp": f[9],
                        "timeout_ms": f[10], "hold_ms": f[11]})
        return {"role": role, "seed": seed, "level": level, "end_ms": end_ms, "mac": mac.hex(),
                "ip": ".".join(map(str, ip)), "server": ".".join(map(str, server)), "ops": ops}
    seed, level, end_ms, unit, nrules, coil, disc, hold, inp, map_size = DEVICE_HEAD.unpack_from(payload)
    rules = []
    for i in range(nrules):
        n, runit, action, plen, delay, pcrc, c0, c1, param = RULE.unpack_from(payload, DEVICE_HEAD.size + i * RULE.size)
        rules.append({"n": n, "unit": runit, "action": action, "pdu_len": plen, "delay_ms": delay,
                      "pdu_crc": pcrc, "cuts": (c0, c1), "param": param})
    return {"role": role, "seed": seed, "level": level, "end_ms": end_ms, "unit": unit, "coil_base": coil,
            "disc_base": disc, "hold_base": hold, "input_base": inp, "map_size": map_size, "rules": rules}


__all__ = ["ADDRESS", "ROLES", "MAGIC", "VERSION", "client_page", "device_page", "pages", "parse", "Op", "Rule"]
