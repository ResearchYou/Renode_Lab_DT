#!/bin/bash
# Inside a pod: compile and run the host suite (firmware/tests/test_pure.c) against a named
# pure source file, optionally with extra compiler flags (for the wrong-file switches).
#   host_suite.sh [FILE.c [CFLAGS...]]
# With no FILE, runs against firmware/src/mp_pure.c. Exit 0 only if every case passes.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
SRC=${1:-"$ROOT/firmware/src/mp_pure.c"}
if [ $# -gt 0 ]; then shift; fi
exec bash "$ROOT/firmware/tests/run.sh" "$SRC" "$@"
