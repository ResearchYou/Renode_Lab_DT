"""The trusted side of the example suite: cases and expected values, no participant code."""

from __future__ import annotations

from labkit.hostjudge import Case

WINDOW_MS = 500  # the requirement in ex.h


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def cases() -> list[Case]:
    out = [Case(f"crc-{len(data)}", "crc16", (data,), crc16(data)) for data in (b"", b"\x01", b"123456789", bytes(range(256)))]
    # The nearest accepted and the nearest rejected delay, and the counter's wrap.
    for start, delay in ((1000, 0), (1000, WINDOW_MS), (1000, WINDOW_MS + 1), (2**32 - 100, WINDOW_MS)):
        group = f"twohand-{start}-{delay}"
        out += [
            Case(f"{group}-init", "th_init", (), (), group=group),
            Case(f"{group}-left", "th_update", (1, 0, start), 0, group=group),
            Case(f"{group}-both", "th_update", (1, 1, (start + delay) % 2**32), int(delay <= WINDOW_MS), group=group),
        ]
    return out
