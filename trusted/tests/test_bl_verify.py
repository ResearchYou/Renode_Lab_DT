"""Host tests for bootprobe/bootloader/bl_verify.c (real p256-m signature verification)."""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

TESTS_DIR = Path(__file__).resolve().parent
TRUSTED = TESTS_DIR.parent
BOOTLOADER = TRUSTED / "bootprobe" / "bootloader"
COMMON = TRUSTED / "common"
P256_DIR = Path("/opt/zephyrproject/modules/crypto/tf-psa-crypto/drivers/p256-m/p256-m")


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ref = _load("sp_ref", COMMON / "sp_ref.py")
sign = _load("sign_image", TRUSTED / "tools" / "sign_image.py")


def _build(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if not (P256_DIR / "p256-m.c").is_file():
        pytest.skip("p256-m.c is not installed in this image")
    out = tmp_path_factory.mktemp("bl_verify_host") / "bl_verify_host"
    cmd = [
        "cc", "-std=gnu11", "-O1", "-w",
        "-DMBEDTLS_PSA_P256M_DRIVER_ENABLED",
        f"-I{BOOTLOADER}", f"-I{COMMON}", f"-I{P256_DIR}", f"-I{BOOTLOADER / 'stubs'}",
        str(TRUSTED / "tests" / "bl_verify_host.c"),
        str(BOOTLOADER / "bl_verify.c"),
        str(COMMON / "sp_image.c"), str(COMMON / "sp_sha256.c"),
        str(P256_DIR / "p256-m.c"),
        "-o", str(out),
    ]
    subprocess.run(cmd, check=True)
    return out


@pytest.fixture(scope="module")
def host_bin(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _build(tmp_path_factory)


def _verify(host_bin: Path, tmp_path: Path, image: bytes, slot: str = "A",
            capacity: int = 0x20000) -> dict[str, int]:
    path = tmp_path / "image.bin"
    path.write_bytes(image)
    proc = subprocess.run([str(host_bin), str(path), slot, hex(capacity)],
                          check=True, capture_output=True, text=True)
    return {k: int(v) for k, v in re.findall(r"(\w+)=(-?\d+)", proc.stdout)}


def _sign(payload: bytes, slot: str = "A", key: str = "sign.key.pem",
          version: int = 0x00010000, counter: int = 1) -> bytes:
    slot_id = ref.SLOT_A if slot == "A" else ref.SLOT_B
    return sign.sign_image(payload, version, counter, slot_id, TRUSTED / "keys" / key)


def test_good_image_rc0(host_bin: Path, tmp_path: Path) -> None:
    img = _sign(sign.dummy_payload(31744, None), "A")
    assert len(img) == 32768
    res = _verify(host_bin, tmp_path, img, "A")
    assert res["rc"] == 0 and res["payload"] == 31744


def test_forged_rc1(host_bin: Path, tmp_path: Path) -> None:
    img = _sign(sign.dummy_payload(31744, None), "A", key="forged.key.pem")
    res = _verify(host_bin, tmp_path, img, "A")
    assert res["rc"] == 1


def test_wrong_slot_rc3(host_bin: Path, tmp_path: Path) -> None:
    img = _sign(sign.dummy_payload(31744, None), "B", version=0x00020000, counter=2)
    res = _verify(host_bin, tmp_path, img, "A")
    assert res["rc"] == 3


def test_flipped_payload_byte_rc6(host_bin: Path, tmp_path: Path) -> None:
    img = bytearray(_sign(sign.dummy_payload(31744, None), "A"))
    img[ref.HEADER_SIZE + 100] ^= 0x01
    res = _verify(host_bin, tmp_path, bytes(img), "A")
    assert res["rc"] == 6


def test_size_beyond_slot_rc4(host_bin: Path, tmp_path: Path) -> None:
    payload = b"\x5a" * (ref.SLOT_PAYLOAD_MAX + 1)
    img = _sign(payload, "A")
    res = _verify(host_bin, tmp_path, img, "A")
    assert res["rc"] == 4
    # Same image behind a capacity smaller than header + payload is also rejected.
    good = _sign(sign.dummy_payload(31744, None), "A")
    short = good[:ref.HEADER_SIZE + 10]
    assert _verify(host_bin, tmp_path, short, "A", capacity=len(short))["rc"] == 4


def test_generated_pubkey_header_matches_pem(tmp_path: Path) -> None:
    out = tmp_path / "bl_pubkey.h"
    subprocess.run([sys.executable, str(TRUSTED / "tools" / "gen_pubkey.py"),
                    "--pubkey", str(TRUSTED / "keys" / "sign.key.pub.pem"),
                    "--out", str(out)], check=True)
    assert out.read_text() == (BOOTLOADER / "bl_pubkey.h").read_text()
    text = out.read_text()
    bytes_in_header = re.findall(r"0x([0-9A-F]{2})", text)
    assert len(bytes_in_header) == 64
    assert "PRIVATE" not in text
