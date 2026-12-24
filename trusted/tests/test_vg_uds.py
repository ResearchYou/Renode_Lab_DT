#!/usr/bin/env python3
"""Python UDS model tests mirroring test_uds.c."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))

import vg_uds_ref  # noqa: E402


def test_seedkey_vector():
    assert vg_uds_ref.seed_key(0x12345678) == 0x5850CD4


def test_reads_and_nrcs():
    server = vg_uds_ref.UdsServer(1)
    assert server.handle(1_000_000, bytes([0x10, 0x03])) == bytes([0x50, 0x03])
    vin = server.handle(1_100_000, bytes([0x22, 0xF1, 0x90]))
    assert vin == bytes([0x62, 0xF1, 0x90]) + b"WGATEVAN000000001"
    sw = server.handle(1_200_000, bytes([0x22, 0xF1, 0x95]))
    assert sw == bytes([0x62, 0xF1, 0x95]) + b"VG03"
    drops = list(range(1, 13))
    reply = server.handle(1_300_000, bytes([0x22, 0xD0, 0x01]), drops)
    assert len(reply) == 51 and reply[:3] == bytes([0x62, 0xD0, 0x01])
    assert int.from_bytes(reply[3:7], "big") == 1
    assert int.from_bytes(reply[47:51], "big") == 12
    assert server.handle(1_400_000, bytes([0x22, 0x12, 0x34])) == bytes([0x7F, 0x22, 0x31])
    assert server.handle(1_500_000, bytes([0x10, 0x04])) == bytes([0x7F, 0x10, 0x12])


def test_security_attempts_delay_and_s3():
    server = vg_uds_ref.UdsServer(1)
    locked = bytes([0x2E, 0xD0, 0x10, 0x00, 0x05])
    assert server.handle(1_000_000, locked)[2] == vg_uds_ref.NRC_SERVICE_NOT_SUPPORTED_IN_SESSION
    assert server.handle(1_010_000, bytes([0x10, 0x03])) == bytes([0x50, 0x03])
    assert server.handle(1_020_000, locked)[2] == vg_uds_ref.NRC_SECURITY_ACCESS_DENIED
    t = 1_100_000
    for attempt in range(3):
        seed_resp = server.handle(t, bytes([0x27, 0x01]))
        seed = int.from_bytes(seed_resp[2:6], "big")
        wrong = vg_uds_ref.seed_key(seed) ^ 1
        r = server.handle(t + 50_000, bytes([0x27, 0x02]) + wrong.to_bytes(4, "big"))
        assert r[2] == (vg_uds_ref.NRC_INVALID_KEY if attempt < 2
                        else vg_uds_ref.NRC_EXCEEDED_ATTEMPTS)
        t += 100_000
    assert server.handle(t, bytes([0x27, 0x01]))[2] == vg_uds_ref.NRC_DELAY_NOT_EXPIRED
    t += 2_000_000
    seed_resp = server.handle(t, bytes([0x27, 0x01]))
    seed = int.from_bytes(seed_resp[2:6], "big")
    key = vg_uds_ref.seed_key(seed)
    assert server.handle(t + 10_000, bytes([0x27, 0x02]) + key.to_bytes(4, "big")) == bytes([0x67, 0x02])
    assert server.handle(t + 20_000, locked) == bytes([0x6E, 0xD0, 0x10])
    assert server.handle(t + 5_040_000, locked)[2] == vg_uds_ref.NRC_SERVICE_NOT_SUPPORTED_IN_SESSION
