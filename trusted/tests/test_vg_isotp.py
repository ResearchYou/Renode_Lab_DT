#!/usr/bin/env python3
"""Python ISO-TP tests against the same vectors as test_isotp.c."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))

import vg_uds_ref  # noqa: E402


def test_single_frame_vector():
    assert vg_uds_ref.encode_sf(b"12345") == bytes.fromhex("0531323334350000")
    rx = vg_uds_ref.IsotpRx()
    assert rx.feed(bytes.fromhex("0531323334350000")) == b"12345"
    assert vg_uds_ref.encode_sf(b"abcdefg") == bytes.fromhex("0761626364656667")


def test_multi_frame_vector():
    payload = bytes([0x62, 0xF1, 0x90]) + b"WGATEVAN000000001"
    ff = bytes.fromhex("101462f190574741")
    cf1 = bytes.fromhex("21544556414e3030")
    cf2 = bytes.fromhex("2230303030303031")
    assert vg_uds_ref.encode_ff(payload) == ff
    assert vg_uds_ref.encode_cf(1, payload[6:13]) == cf1
    assert vg_uds_ref.encode_cf(2, payload[13:20]) == cf2
    rx = vg_uds_ref.IsotpRx()
    assert rx.feed(ff, 0, 5) is None
    assert rx.fc_to_send == bytes.fromhex("3000050000000000")
    assert rx.feed(cf1) is None
    assert rx.feed(cf2) == payload


def test_tx_flow_control_and_vectors():
    payload = bytes(range(30))
    tx = vg_uds_ref.IsotpTx(payload)
    frames = [tx.next_frame()]
    assert tx.waiting_fc
    assert tx.next_frame() is None
    assert tx.feed_fc(vg_uds_ref.encode_fc(2, 5, 1)) == 0
    assert tx.feed_fc(vg_uds_ref.encode_fc(2, 5)) == 1
    frames.append(tx.next_frame())
    frames.append(tx.next_frame())
    assert tx.waiting_fc
    assert tx.feed_fc(vg_uds_ref.encode_fc(2, 5)) == 1
    frames.append(tx.next_frame())
    frames.append(tx.next_frame())
    assert tx.done
    assert frames[-1][0] == 0x24
    assert [f[0] & 0x0F for f in frames[1:]] == [1, 2, 3, 4]
    assert vg_uds_ref.stmin_us(5) == 5000
    assert vg_uds_ref.stmin_us(0xF5) == 500


def test_reassembly_errors():
    payload = bytes(range(20))
    rx = vg_uds_ref.IsotpRx()
    rx.feed(vg_uds_ref.encode_ff(payload))
    try:
        rx.feed(vg_uds_ref.encode_cf(2, payload[6:13]))
    except ValueError:
        pass
    else:
        raise AssertionError("sequence error not detected")
