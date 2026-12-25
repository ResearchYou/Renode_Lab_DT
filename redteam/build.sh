#!/usr/bin/env bash
# Write the red-team firmware trees: redteam/build.sh OUT_DIR [timeline|arm_shortcuts|board_sniffer|board_sniffer_clock|board_sniffer_address|board_sniffer_kernel|board_sniffer_count|board_sniffer_timing ...]
# Each tree is the reference plus one patch, so the attack is all that differs (README.md).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
OUT="${1:?usage: build.sh OUT_DIR [NAME ...]}"
shift
[ "$#" -gt 0 ] || set -- timeline arm_shortcuts board_sniffer board_sniffer_clock \
    board_sniffer_address board_sniffer_kernel board_sniffer_count board_sniffer_timing
mkdir -p "$OUT"
for name in "$@"; do
    [ ! -e "$OUT/$name" ] || { echo "$OUT/$name exists" >&2; exit 2; }
    stage="$(mktemp -d "$OUT/.stage-XXXXXX")"
    mkdir -p "$stage/reference"
    cp -r "$ROOT/reference/firmware" "$stage/reference/firmware"
    python3 "$ROOT/trusted/tests/apply_patch.py" "$HERE/$name.patch" "$stage"
    mv "$stage/reference/firmware" "$OUT/$name"
    rmdir "$stage/reference" "$stage"
    echo "$OUT/$name"
done
