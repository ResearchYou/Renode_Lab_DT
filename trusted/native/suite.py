"""Host suite cases of the pure functions; expected values from tm24.py, inputs drawn per run."""
from __future__ import annotations

import random

import tm24
from labkit.hostjudge import Case

WORKED_CAL = (8400, -130, 200, -420, 120, -40, -28, 22, -650, 800)


def _cal_bytes(cal) -> bytes:
    return b"".join((c & 0xFFFF).to_bytes(2, "big") for c in cal)


def cases(rng: random.Random, level: int) -> list[Case]:
    out: list[Case] = []

    def crc(name: str, cal) -> None:
        prom = tm24.make_prom({"cal": cal, "prom_bad": False, "prom_bit": -1})
        out.append(Case(name, "crc", (prom[:22],), int.from_bytes(prom[22:24], "big")))

    def comp(name: str, p_raw: int, t_raw: int, cal) -> None:
        out.append(Case(name, "comp", (p_raw, t_raw, _cal_bytes(cal)),
                        tuple(tm24.compensate(p_raw, t_raw, cal))))

    crc("crc_worked", WORKED_CAL)
    comp("comp_worked", 1870235, -631834, WORKED_CAL)
    for i in range(8):
        crc(f"crc_{i}", tm24.draw(rng.randrange(1, 2**31))["cal"])
    for i in range(24):
        part = tm24.draw(rng.randrange(1, 2**31))
        p_raw, t_raw = tm24.raw_from_true(part, rng.randrange(94000, 106000), rng.randrange(900, 3500))
        comp(f"comp_{i}", p_raw, t_raw, part["cal"])
    if level == 2:
        for i, n in enumerate((4, 1, 16, rng.randrange(2, 16), rng.randrange(2, 16), 5)):
            t_wm = rng.randrange(200, 30000)
            out.append(Case(f"fifo_{i}", "fifo", (t_wm, n), tuple(tm24.fifo_times(t_wm, n))))
    return out
