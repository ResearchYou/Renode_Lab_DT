#!/usr/bin/env bash
# Host sample tests: the given frame layer and control functions, then your transactions and
# schedule on a fake clock and a fake bus. The fast loop before a twin run.
#
#     firmware/tests/run.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$(dirname "$HERE")"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT
CC=(gcc -std=gnu11 -Wall -Werror -Wextra -I"$APP/include" -I"$APP/src")

"${CC[@]}" "$HERE/test_modbus.c" "$APP/src/modbus.c" -o "$OUT/test_modbus"
"$OUT/test_modbus"
"${CC[@]}" "$HERE/test_control.c" "$APP/src/control.c" -o "$OUT/test_control" -lm
"$OUT/test_control"
"${CC[@]}" -Wno-unused-parameter -I"$HERE/fake" "$HERE/test_master.c" "$APP/src/transact.c" "$APP/src/sched.c" "$APP/src/modbus.c" \
    -o "$OUT/test_master"
"$OUT/test_master"
