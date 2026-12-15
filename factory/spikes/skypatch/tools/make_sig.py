#!/usr/bin/env python3
"""Write the ECDSA P-256 : RSA-2048 test vector the spike's ``crypto`` run reads.

    make_sig.py --out /tmp/sk/vector.bin

The output is the raw flash content of slot A as the ``crypto`` run needs it: the
1 KiB header chunk at slot base (off the slot's erased 0xFF filler), then a 60 KiB
payload. The header opens with the SPK1 magic so the app's slot check passes. The
payload is the spike pattern ``byte = (offset * 7 + 3) & 0xFF`` with ``offset``
counted from the payload start, exactly the app's ``pattern(offset)``, so the app
can check that it hashed the right bytes. Each record is ``<tag> <length> <payload>``:

- ``DIG\xc2`` + SHA-256 of the 60 KiB payload   -> the hash the app must reproduce
- ``SIGE`` + 64-byte ECDSA P-256 (r || s over that digest)
- ``PUKE`` + 65-byte uncompressed P-256 public point
- ``SIGR`` + 256-byte PKCS#1 v1.5 RSA-2048 signature
- ``PUCR`` + 256-byte RSA-2048 modulus

``psa_verify_hash`` verifies a digest directly, so the signatures are made over the
digest too. If the image cannot make RSA keys the RSA records stay 0xFF-filled and
the app logs the PSA import error instead.

The private keys are test material for one run.
"""

from __future__ import annotations

import argparse
import hashlib
import struct
from pathlib import Path

HEADER_BYTES = 1024  # one chunk: the app reads them like every other chunk
PATTERN_BYTES = 60 * 1024
IMAGE_MAGIC = 0x53504B31  # "SPK1"
# The header word the bootloader checks: vector table at slot + 0x100, 32 image vectors.
PAYLOAD_HEADER = 0x00000120
ECDSA_SIGNATURE_BYTES = 64
PUBLIC_KEY_BYTES = 65
RSA_SIGNATURE_BYTES = 256
RSA_MODULUS_BYTES = 256


def pattern(size: int) -> bytes:
    return bytes((offset * 7 + 3) & 0xFF for offset in range(size))


def record(tag: bytes, payload: bytes) -> bytes:
    assert len(tag) == 4
    return tag + struct.pack("<I", len(payload)) + payload


def header(payload: bytes) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import Prehashed, decode_dss_signature
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    digest = hashlib.sha256(payload).digest()
    key = ec.generate_private_key(ec.SECP256R1())
    r, s = decode_dss_signature(key.sign(digest, ec.ECDSA(Prehashed(hashes.SHA256()))))
    public = key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    assert len(public) == PUBLIC_KEY_BYTES
    out = struct.pack("<II", IMAGE_MAGIC, PAYLOAD_HEADER) + record(b"DIG\xc2", digest)
    out += record(b"SIGE", r.to_bytes(32, "big") + s.to_bytes(32, "big")) + record(b"PUKE", public)
    blanks = record(b"SIGR", b"\xFF" * RSA_SIGNATURE_BYTES) + record(b"PUCR", b"\xFF" * RSA_MODULUS_BYTES)
    try:
        out += rsa_pair(digest)
    except Exception as error:  # RSA needs its own import; ECDSA is what the scenario uses
        print(f"rsa pair skipped: {error}")
        out += blanks
    return out


def rsa_pair(digest: bytes) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding, rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    signature = key.sign(digest, padding.PKCS1v15(), hashes.SHA256())
    return record(b"SIGR", signature) + record(b"PUCR", key.public_key().public_numbers().n.to_bytes(
        RSA_MODULUS_BYTES, "big"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    payload = pattern(PATTERN_BYTES)
    records = header(payload)
    if len(records) > HEADER_BYTES:
        raise SystemExit(f"records are {len(records)} bytes, the header holds {HEADER_BYTES}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(records.ljust(HEADER_BYTES, b"\xFF") + payload)
    print(f"{args.out}: {HEADER_BYTES + PATTERN_BYTES} bytes, sha256(payload) "
          f"{hashlib.sha256(payload).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())