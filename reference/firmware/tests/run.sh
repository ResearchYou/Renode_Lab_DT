#!/usr/bin/env bash
# Host sample tests: build with -Wall -Werror and run the frame layer (spec section 7), then the
# sample control tests from problem.md. This is the fast loop before a twin run.
#
#     firmware/tests/run.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$(dirname "$HERE")"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT

gcc -std=c11 -Wall -Werror -Wextra -I"$APP/src" "$HERE/test_modbus.c" "$APP/src/modbus.c" -o "$OUT/test_modbus"
"$OUT/test_modbus"

gcc -std=c11 -Wall -Werror -Wextra -I"$APP/include" -I"$APP/src" "$HERE/test_control.c" "$APP/src/control.c" \
    -o "$OUT/test_control" -lm
"$OUT/test_control"