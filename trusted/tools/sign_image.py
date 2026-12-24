#!/usr/bin/env python3
"""Sign a SkyPatch slot image (spec section 3): ECDSA P-256 over the header sha256 field.

Header layout: the sha256 field at 0x20 is sha256(header[0..0x1F] || payload); the 64-byte
signature (r||s, big-endian) at 0x40 signs that digest as a prehashed message.

Usage:
    python3 sign_image.py --dummy 31744 --version 0x00020001 --counter 2 --slot A \
        --key keys/sign.key.pem --out v2-a.bin [--marker bad]
    python3 sign_image.py --gen-key --key keys/sign.key.pem   # writes the public key too
    python3 sign_image.py --pubkey keys/sign.key.pem --pubout keys/sign.pub.pem

The dummy payload is deterministic: 31 KiB of 0x5A bytes with the marker "SPMARK-" (7 bytes)
at offset 0x100 and "HEALTH=bad" (10 bytes) at 0x200 for the v2-bad case; a payload file may
be given with --payload instead of --dummy.
"""

from __future__ import annotations

import argparse
import importlib.util
import struct
import sys
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

COMMON = Path(__file__).resolve().parent.parent / "common"
DAEMON_MARKER = ("SPMARK-", 0x100)
BAD_MARKER = (b"HEALTH=bad", 0x200)


def _load_ref() -> Any:
    spec = importlib.util.spec_from_file_location("sp_ref", COMMON / "sp_ref.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["sp_ref"] = module
    spec.loader.exec_module(module)
    return module


ref = _load_ref()


def dummy_payload(size: int, marker: str | None) -> bytes:
    """Deterministic 31 KiB payload; the marker lets the app's health check decide to crash."""
    data = bytearray(b"\x5a" * size)
    if size >= DAEMON_MARKER[1] + len(DAEMON_MARKER[0]):
        data[DAEMON_MARKER[1] : DAEMON_MARKER[1] + len(DAEMON_MARKER[0])] = DAEMON_MARKER[0].encode()
    if marker == "bad" and size >= BAD_MARKER[1] + len(BAD_MARKER[0]):
        data[BAD_MARKER[1] : BAD_MARKER[1] + len(BAD_MARKER[0])] = BAD_MARKER[0]
    return bytes(data)


def parse_version(text: str) -> int:
    v = int(text, 0)
    if v < 0 or v > 0xFFFFFFFF:
        raise ValueError("version out of range")
    return v


def parse_slot(text: str) -> int:
    if text in ("A", "a", "0"):
        return ref.SLOT_A
    if text in ("B", "b", "1"):
        return ref.SLOT_B
    raise ValueError("slot must be A or B")


def _prehashed(algorithm: Any) -> Any:
    try:
        from cryptography.hazmat.primitives.asymmetric.utils import Prehashed
    except ImportError:
        from cryptography.hazmat.primitives import hashes as _hashes

        return _hashes.Prehashed(algorithm)
    return Prehashed(algorithm)


def sign_image(payload: bytes, version: int, counter: int, slot: int, key_path: Path) -> bytes:
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

    key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(key.curve, ec.SECP256R1):
        raise ValueError("signing key is not a P-256 private key")
    h = ref.Header(
        image_version=version,
        security_counter=counter,
        load_address=ref.slot_base(slot) + ref.PAYLOAD_OFFSET,
        payload_size=len(payload),
        target_slot=slot,
        flags=ref.FLAG_REQUIRES_CONFIRM,
    )
    header = ref.header_pack(h)
    h.sha256 = ref.image_hash(header, payload)
    header = ref.header_pack(h)
    # RFC 6979 nonces: the same key and image always give the same signature, so the
    # image set (and the lab image built from it) is reproducible.
    der = key.sign(h.sha256, ec.ECDSA(_prehashed(hashes.SHA256()), deterministic_signing=True))
    r, s = decode_dss_signature(der)
    h.signature = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    return ref.header_pack(h) + payload


def generate_key(key_path: Path) -> None:
    key = ec.generate_private_key(ec.SECP256R1())
    key_path.parent.mkdir(parents=True, exist_ok=True)
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    key_path.with_suffix(".pub.pem").write_bytes(
        key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--payload", type=Path, help="payload file (default: dummy 31 KiB)")
    ap.add_argument("--dummy", type=int, default=None, help="generate a deterministic dummy payload of N bytes")
    ap.add_argument("--version", default="0x00010000")
    ap.add_argument("--counter", type=int, default=1)
    ap.add_argument("--slot", default="A")
    ap.add_argument("--key", type=Path, default=COMMON.parent / "keys" / "sign.key.pem")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--marker", default=None, help="'bad' marks the payload to fail the health check")
    ap.add_argument("--gen-key", action="store_true")
    ap.add_argument("--truncate", type=int, default=0, help="cut this many payload bytes after signing")
    args = ap.parse_args(argv)

    if args.gen_key:
        generate_key(args.key)
        return 0
    if args.out is None:
        ap.error("--out is required")
    if args.payload is not None:
        payload = args.payload.read_bytes()
    else:
        size = args.dummy if args.dummy is not None else 31 * 1024
        payload = dummy_payload(size, args.marker)
    img = sign_image(payload, parse_version(args.version), args.counter, parse_slot(args.slot), args.key)
    if args.truncate:
        img = img[:-args.truncate]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(img)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())