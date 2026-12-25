#!/usr/bin/env python3
"""Tests for trusted/tools/sign_image.py.

usage:
    python3 -m pytest -q trusted/tests/test_tools.py
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("cryptography", reason="signing needs the image's Python")

TESTS_DIR = Path(__file__).resolve().parent
TRUSTED = TESTS_DIR.parent
COMMON = TRUSTED / "common"
TOOLS = TRUSTED / "tools"
KEYS = TRUSTED / "keys"


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ref = _load("sp_ref", COMMON / "sp_ref.py")
sign = _load("sign_image", TOOLS / "sign_image.py")


def test_sign_and_verify_roundtrip(tmp_path: Path) -> None:
    payload = sign.dummy_payload(4096, None)
    img = sign.sign_image(payload, 0x00020000, 2, ref.SLOT_A, KEYS / "sign.key.pem")
    assert len(img) == ref.HEADER_SIZE + len(payload)
    ok, why = ref.verify_image(img, (KEYS / "sign.key.pub.pem").read_bytes())
    assert ok, why
    h = ref.header_parse(img)
    assert h.target_slot == ref.SLOT_A and h.security_counter == 2 and h.image_version == 0x00020000
    assert h.load_address == ref.SLOT_A_BASE + ref.PAYLOAD_OFFSET and h.flags == ref.FLAG_REQUIRES_CONFIRM
    assert (h.signature[:32] + h.signature[32:]) == h.signature and len(h.signature) == 64


def test_forged_signature_is_rejected(tmp_path: Path) -> None:
    payload = sign.dummy_payload(4096, None)
    img = sign.sign_image(payload, 0x00020000, 2, ref.SLOT_A, KEYS / "forged.key.pem")
    ok, why = ref.verify_image(img, KEYS.joinpath("sign.key.pub.pem").read_bytes())
    assert not ok and "signature" in why


def test_header_change_breaks_hash(tmp_path: Path) -> None:
    payload = sign.dummy_payload(4096, "bad")
    img = bytearray(sign.sign_image(payload, 0x00020000, 2, ref.SLOT_B, KEYS / "sign.key.pem"))
    assert ref.verify_image(bytes(img), (KEYS / "sign.key.pub.pem").read_bytes())[0]
    img[0x0C] ^= 1  # security counter changed: the signature covers the header sha256 field
    ok, why = ref.verify_image(bytes(img), (KEYS / "sign.key.pub.pem").read_bytes())
    assert not ok and "hash" in why


def test_dummy_payload_markers() -> None:
    good = sign.dummy_payload(31744, None)
    bad = sign.dummy_payload(31744, "bad")
    assert len(good) == len(bad) == 31744
    assert good[0x100:0x107] == b"SPMARK-" and bad[0x100:0x107] == b"SPMARK-"
    assert good[0x200:0x20A] != b"HEALTH=bad" and bad[0x200:0x20A] == b"HEALTH=bad"
    assert good[0x107:0x200] == bad[0x107:0x200]
