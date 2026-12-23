#!/usr/bin/env bash
# Host gate of the frame layer: build with -Wall -Werror and run (spec section 7).
#
#     reference/firmware/tests/run.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$(dirname "$HERE")"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT

gcc -std=c11 -Wall -Werror -Wextra -I"$APP/src" "$HERE/test_modbus.c" "$APP/src/modbus.c" -o "$OUT/test_modbus"
"$OUT/test_modbus"