#!/bin/bash
# Inside a pod: compile and run firmware/tests/test_frame.c against a named codec.
#   host_suite.sh stub|smoke [extra compiler flags...]
#   e.g. host_suite.sh smoke -DWRONG_FCS_INIT
set -u
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
CODEC_NAME=${1:-}
[ $# -gt 0 ] && shift
case "$CODEC_NAME" in
  stub) CODEC="$ROOT/firmware/src/ml_frame.c" ;;
  smoke) CODEC="$ROOT/trusted/smoke/smoke/ml_frame.c" ;;
  /*) CODEC="$CODEC_NAME" ;;
  *) echo "usage: host_suite.sh stub|smoke|PATH [cc flags...]"; exit 2 ;;
esac
echo "HOST SUITE codec=$CODEC_NAME $*"
bash "$ROOT/firmware/tests/run.sh" "$CODEC" "$@"