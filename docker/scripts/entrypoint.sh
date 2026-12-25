#!/usr/bin/env bash
# Run the QuakeNet core scenario against the participant firmware in /workspace/firmware.
#
#     exec /workspace/scripts/entrypoint.sh
#
# harness/tools/grade.py does the work and writes labkit's results.json and report.html to
# /workspace/output. The event is drawn from a fresh seed after the build; the report names it,
# and QN_SEED=<n> replays it; QN_MATRIX=1 is for mutant matrices only (grade.py). Exit status: 0 pass, 1 fail, 3 void (the platform could not judge
# the run; it does not count).
set -uo pipefail

FIRMWARE=/workspace/firmware
HARNESS=/workspace/harness
OUT=/workspace/output

if [ ! -f "$FIRMWARE/CMakeLists.txt" ]; then
    echo "no participant firmware under $FIRMWARE; using the starter" >&2
    FIRMWARE=/workspace/firmware_seed
fi
mkdir -p "$OUT"
chmod go-w "$OUT"

# From / and with -P: no module is imported from a directory the participant can write.
cd /
python3 -P "$HARNESS/tools/grade.py" --firmware "$FIRMWARE" --out "$OUT" \
    --cache "$HARNESS/zcache" --protect /workspace/scripts \
    --trusted "$HARNESS" --trusted /workspace/scripts --trusted /opt/labkit \
    --quick /opt/renode --quick /opt/zephyrproject --quick /opt/zephyr-sdk \
    --quick /opt/zephyr-venv
status=$?
case "$status" in
    0 | 1 | 3) exit "$status" ;;
    *) echo "grade.py stopped with exit status $status: the run is void" >&2; exit 3 ;;
esac
