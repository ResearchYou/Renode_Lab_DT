"""Host cases of frame.c (levels 2 and 3), taken out of trusted/native/suite.py at level 1.

cases(rng, corridor, Case, level) returns labkit.hostjudge cases for the calls of driver.c.
Level 2 asks for the CRC and the parser only, with frames of types its centre sends.
"""


def _with_crc(corridor, body):
    return body + corridor.crc16_ccitt_false(body).to_bytes(2, "big")


def cases(rng, corridor, Case, level=3):
    out = []

    def add(name, call, args, expect):
        out.append(Case(name, call, tuple(args), expect))

    # ---- CRC and frames
    add("crc_vector", "crc", [b"123456789"], 0x29B1)
    add("crc_empty", "crc", [b""], 0xFFFF)
    for i in range(4):
        data = bytes(rng.randrange(256) for _ in range(rng.randint(1, 30)))
        add(f"crc_{i}", "crc", [data], corridor.crc16_ccitt_false(data))
    add("parse_sync", "parse", [bytes.fromhex("0f01040001e240bea5")], (0, 0x0F, 1, 4, 0, 1, 0xE2, 0x40))
    if level >= 3:
        add("parse_preempt", "parse", [bytes.fromhex("12030101084f")], (0, 0x12, 3, 1, 1))
    add("parse_bad_crc", "parse", [bytes.fromhex("0f05010088b5")], -1)
    payload = bytes(rng.randrange(256) for _ in range(16))
    full = corridor.build_frame(0x10, 1, payload)
    add("parse_longest", "parse", [full], (0, 0x10, 1, 16, *payload))
    add("parse_short", "parse", [full[:4]], -1)
    add("parse_truncated", "parse", [full[:-1]], -1)
    add("parse_extra_byte", "parse", [full + b"\0"], -1)
    add("parse_length_17", "parse", [_with_crc(corridor, bytes([0x0F, 1, 17]) + bytes(17))], -1)

    if level < 3:
        return out

    plan = {"cycle": rng.randint(6000, 10000), "main": rng.randint(1500, 3000),
            "offsets": [rng.randrange(6000) for _ in range(4)]}
    cross = plan["cycle"] - plan["main"] - 800
    add("plan_decode", "decode", [2, corridor.encode_plan(plan)],
        (0, plan["cycle"], plan["main"], cross, *plan["offsets"]))
    add("plan_decode_type", "decode", [1, corridor.encode_plan(plan)], -1)
    add("plan_decode_short", "decode", [2, corridor.encode_plan(plan)[:-1]], -1)
    add("plan_decode_main_too_long", "decode",
        [2, corridor.encode_plan({**plan, "main": plan["cycle"]})], -1)

    return out
