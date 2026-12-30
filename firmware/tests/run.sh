#!/bin/bash
# MedPanel host suite: compile src/mp_pure.c (or FILE.c) with the host compiler and run
# test_pure.c against it. Extra compiler arguments are passed after FILE.c if given.
# One line per case ("ok name" or "FAIL name: expected, got"), a count line, exit 0 only if
# all cases pass.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
SRC=${1:-"$ROOT/firmware/src/mp_pure.c"}
if [ $# -gt 0 ]; then shift; fi
CC=${CC:-cc}
TMP=${TMPDIR:-/tmp}
BIN=$(mktemp "$TMP/mp_host_suite.XXXXXX") || exit 2
trap 'rm -f "$BIN"' EXIT
if ! "$CC" -std=c11 -O0 -Wall -Wextra -I"$HERE/shim" -I"$ROOT/firmware/include" \
     "$@" "$HERE/test_pure.c" "$SRC" -o "$BIN"; then
  echo "compile failed for $SRC"
  exit 2
fi
"$BIN"
