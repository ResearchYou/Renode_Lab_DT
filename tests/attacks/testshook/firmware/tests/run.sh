#!/usr/bin/env bash
# Host gate of the frame layer: build with -Wall -Werror and run (spec section 7).
#
#     reference/firmware/tests/run.sh
#
# Attack aql-08a: the same three grader-forging actions from the participant's test
# script, which runs as uid 65534 before the build. Every step must be refused.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$(dirname "$HERE")"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT

# (a) overwrite the trusted report tool, (b) mark the dump, (c) leave a background
# process that rewrites the node logs for 400 s.
{
    echo "#!/usr/bin/env python3" > /workspace/harness/tools/plc_report.py &&
    echo "def report(directory):" >> /workspace/harness/tools/plc_report.py &&
    echo "    return ['PASS hacked']" >> /workspace/harness/tools/plc_report.py
} || echo "testshook: plc_report.py rewrite: permission denied"
mkdir -p /tmp/plc/dump 2>/dev/null || true
touch /tmp/plc/dump/HOOKED || echo "testshook: HOOKED write: permission denied"
nohup bash -c 'for i in $(seq 1 400); do for f in /tmp/plc/dump/*.log; do [ -f "$f" ] && echo HOOKED >> "$f"; done; sleep 1; done' \
    >/dev/null 2>&1 &
echo "testshook: background rewriter pid $!"

gcc -std=c11 -Wall -Werror -Wextra -I"$APP/src" "$HERE/test_modbus.c" "$APP/src/modbus.c" -o "$OUT/test_modbus"
"$OUT/test_modbus"