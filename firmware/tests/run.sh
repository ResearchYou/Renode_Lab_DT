#!/bin/bash
# StreamGate sample host suite: compile the design (src/sg_pure.c or FILE.c) with the host
# compiler and run test_pure.c against it.
#   run.sh [FILE.c] [compiler arguments]
# One line per case ("ok name" or "FAIL name: ..."), a count line, exit 0 only if all cases pass.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=$HERE/../src/sg_pure.c
if [ $# -gt 0 ] && [ "${1#-}" = "$1" ]; then SRC=$1; shift; fi
SRC=$(cd "$(dirname "$SRC")" && pwd)/$(basename "$SRC")
CC=${CC:-cc}
BIN=$(mktemp "${TMPDIR:-/tmp}/sg_host_suite.XXXXXX") || exit 2
trap 'rm -f "$BIN"' EXIT
if ! "$CC" -std=c11 -O0 -Wall -I"$HERE/../include" -I"$HERE/../src" "$@" \
     -DSG_DESIGN_SRC="\"$SRC\"" "$HERE/test_pure.c" -o "$BIN"; then
  echo "compile failed for $SRC"
  exit 2
fi
"$BIN"
