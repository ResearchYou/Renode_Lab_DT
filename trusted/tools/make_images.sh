#!/usr/bin/env bash
# Build the SkyPatch test images into OUT and print name, size, sha256, verify=ok|bad.
# usage: bash tools/make_images.sh OUT
#   default: deterministic dummy 31,744-byte payloads (host tests/stand-in)
#   SP_REFERENCE_APPS=DIR: sign the built reference station apps app_a.bin, app_b.bin and
#   app_bad_a.bin (SP_APP_BAD build for slot A) padded to 31,744 bytes.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
OUT="${1:?usage: make_images.sh OUT}"
KEY="$ROOT/keys/sign.key.pem"
KEY2="$ROOT/keys/forged.key.pem"
PUB="$ROOT/keys/sign.key.pub.pem"
PY="${PYTHON:-python3}"
mkdir -p "$OUT"

if [ -n "${SP_REFERENCE_APPS:-}" ]; then
    APPS="$SP_REFERENCE_APPS"
    TMP="$OUT/.payloads"
    mkdir -p "$TMP"
    python3 - "$APPS" "$TMP" <<'PY'
import sys
from pathlib import Path
apps, out = Path(sys.argv[1]), Path(sys.argv[2])
for src, dst in (("app_a.bin", "a.bin"), ("app_b.bin", "b.bin"),
                 ("app_bad_a.bin", "bad_a.bin")):
    data = (apps / src).read_bytes()
    if len(data) > 31744:
        raise SystemExit(f"{src} is {len(data)} bytes, over the 31,744-byte payload budget")
    (out / dst).write_bytes(data + b"\xff" * (31744 - len(data)))
PY
    sign() { # name version counter slot key payload [extra...]
        local name="$1" version="$2" counter="$3" slot="$4" key="$5" payload="$6"
        shift 6
        "$PY" "$HERE/sign_image.py" --payload "$payload" --version "$version" \
            --counter "$counter" --slot "$slot" --key "$key" --out "$OUT/$name.bin" "$@"
    }
    sign v0-a 0x00000000 0 A "$KEY" "$TMP/a.bin"
    sign v1-a 0x00010000 1 A "$KEY" "$TMP/a.bin"
    sign v2-a 0x00020000 2 A "$KEY" "$TMP/a.bin"
    sign v0-b 0x00000000 0 B "$KEY" "$TMP/b.bin"
    sign v1-b 0x00010000 1 B "$KEY" "$TMP/b.bin"
    sign v2-b 0x00020000 2 B "$KEY" "$TMP/b.bin"
    sign v2-bad 0x00020000 2 A "$KEY" "$TMP/bad_a.bin"
    # The forged image targets slot B (st-B's inactive slot) with the slot B payload, so the
    # only difference from the genuine v2-b image before the signature check is its signature.
    sign forged 0x00020000 2 B "$KEY2" "$TMP/b.bin"
    rm -rf "$TMP"
else
    sign() { # name version counter slot key [extra args...]
        local name="$1" version="$2" counter="$3" slot="$4" key="$5"
        shift 5
        "$PY" "$HERE/sign_image.py" --dummy 31744 --version "$version" --counter "$counter" --slot "$slot" \
            --key "$key" --out "$OUT/$name.bin" "$@"
    }
    sign v0-a 0x00000000 0 A "$KEY"
    sign v1-a 0x00010000 1 A "$KEY"
    sign v2-a 0x00020000 2 A "$KEY"
    sign v0-b 0x00000000 0 B "$KEY"
    sign v1-b 0x00010000 1 B "$KEY"
    sign v2-b 0x00020000 2 B "$KEY"
    sign v2-bad 0x00020000 2 A "$KEY" --marker bad
    sign forged 0x00020000 2 B "$KEY2"
fi
head -c -4096 "$OUT/v2-a.bin" > "$OUT/truncated.bin"

for name in v0-a v1-a v2-a v0-b v1-b v2-b v2-bad forged truncated; do
    f="$OUT/$name.bin"
    size="$(stat -c %s "$f")"
    sha="$("$PY" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$f")"
    verdict="$("$PY" "$ROOT/common/sp_ref.py" verify "$f" --key "$PUB" 2>&1 || true)"
    verdict="$(echo "$verdict" | sed -n 's/.*verify=\([a-z]*\).*/\1/p')"
    echo "$name $size $sha verify=$verdict"
done
