#!/usr/bin/env bash
# Build the SkyPatch test images into OUT and print name, size, sha256, verify=ok|bad.
# usage: bash tools/make_images.sh OUT
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
OUT="${1:?usage: make_images.sh OUT}"
KEY="$ROOT/keys/sign.key.pem"
KEY2="$ROOT/keys/forged.key.pem"
PUB="$ROOT/keys/sign.key.pub.pem"
PY="${PYTHON:-python3}"
mkdir -p "$OUT"

sign() { # name version counter slot key [extra args...]
    local name="$1" version="$2" counter="$3" slot="$4" key="$5"
    shift 5
    "$PY" "$HERE/sign_image.py" --dummy 61440 --version "$version" --counter "$counter" --slot "$slot" \
        --key "$key" --out "$OUT/$name.bin" "$@"
}

sign v0-a 0x00000000 0 A "$KEY"
sign v1-a 0x00010000 1 A "$KEY"
sign v2-a 0x00020000 2 A "$KEY"
sign v0-b 0x00000000 0 B "$KEY"
sign v1-b 0x00010000 1 B "$KEY"
sign v2-b 0x00020000 2 B "$KEY"
sign v2-bad 0x00020000 2 A "$KEY" --marker bad
sign forged 0x00020000 2 A "$KEY2"
head -c -4096 "$OUT/v2-a.bin" > "$OUT/truncated.bin"

for name in v0-a v1-a v2-a v0-b v1-b v2-b v2-bad forged truncated; do
    f="$OUT/$name.bin"
    size="$(stat -c %s "$f")"
    sha="$("$PY" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$f")"
    verdict="$("$PY" "$ROOT/common/sp_ref.py" verify "$f" --key "$PUB" 2>&1 || true)"
    verdict="$(echo "$verdict" | sed -n 's/.*verify=\([a-z]*\).*/\1/p')"
    echo "$name $size $sha verify=$verdict"
done