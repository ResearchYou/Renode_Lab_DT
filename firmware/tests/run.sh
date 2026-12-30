#!/bin/bash
# MeterLink host suite: compile src/ml_frame.c with the host compiler and run the SPEC 7 cases.
#   run.sh [CODEC.c] [extra compiler flags...]   (default codec: ../src/ml_frame.c)
set -u
DIR=$(cd "$(dirname "$0")" && pwd)
CC=${CC:-cc}
CODEC=${1:-$DIR/../src/ml_frame.c}
[ $# -gt 0 ] && shift
LEVEL_FLAG=-DLEVEL=${LEVEL:-1}
for arg in "$@"; do
    case "$arg" in -DLEVEL=*) LEVEL_FLAG= ;; esac
done
TMP=$(mktemp -d "${TMPDIR:-/tmp}/ml_host.XXXXXX") || exit 1
trap 'rm -rf "$TMP"' EXIT
if ! "$CC" -std=c11 -Wall -Wextra -O2 -I "$DIR/shim" -I "$DIR/../include" \
      $LEVEL_FLAG "$@" "$DIR/test_frame.c" "$CODEC" -o "$TMP/test_frame"; then
    echo "build failed"
    exit 2
fi
"$TMP/test_frame"