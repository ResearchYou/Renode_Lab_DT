#!/usr/bin/env python3
"""Generate the two test keys in trusted/keys/ (run once; the files are committed).

sign.key.pem / sign.key.pub.pem: the fleet test signing key (ECDSA P-256).
forged.key.pem: the attacker's second key, used for the forged test image.

usage:
    python3 trusted/tools/gen_keys.py trusted/keys
"""

from __future__ import annotations

import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def write_key(path: Path) -> None:
    key = ec.generate_private_key(ec.SECP256R1())
    path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    path.with_suffix(".pub.pem").write_bytes(
        key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    out = Path(args[0] if args else Path(__file__).resolve().parent.parent / "keys")
    out.mkdir(parents=True, exist_ok=True)
    write_key(out / "sign.key.pem")
    write_key(out / "forged.key.pem")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())