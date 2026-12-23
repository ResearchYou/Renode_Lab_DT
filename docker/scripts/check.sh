#!/usr/bin/env bash
# Local check for participants: runs the same object inspection as the graded
# build and then the small sample suite. A refusal here costs no twin run.
#   check.sh [FIRMWARE_DIR]
# Without an argument: the current directory when it holds ghost_protocol.c, else
# /workspace/firmware (challenge image), else /home/coder/challenge/firmware (IDE).
# The sample suite comes from the image (/workspace/support/check) or, in the IDE,
# from the firmware directory's own tests/.
set -euo pipefail

SCRIPT_FILE="$(readlink -f "${BASH_SOURCE[0]}")"
SCRIPT_DIR="$(dirname "$SCRIPT_FILE")"
if [ $# -ge 1 ]; then
    FIRMWARE_DIR="$1"
elif [ -f ./ghost_protocol.c ]; then
    FIRMWARE_DIR="$PWD"
elif [ -d /workspace/firmware ]; then
    FIRMWARE_DIR=/workspace/firmware
else
    FIRMWARE_DIR=/home/coder/challenge/firmware
fi
SAMPLE_DIR="${GHOSTTAG_CHECK_SAMPLE_DIR:-/workspace/support/check}"
if [ ! -f "$SAMPLE_DIR/test_protocol.c" ]; then
    SAMPLE_DIR="$FIRMWARE_DIR/tests"
fi
SAMPLE_TEST="$SAMPLE_DIR/test_protocol.c"

if [ ! -f "$FIRMWARE_DIR/ghost_protocol.c" ] || [ ! -f "$FIRMWARE_DIR/include/ghost_protocol.h" ]; then
    echo "[ERROR] $FIRMWARE_DIR does not look like the firmware directory (ghost_protocol.c and include/ghost_protocol.h are missing)" >&2
    exit 2
fi
if [ ! -f "$SAMPLE_TEST" ]; then
    echo "[ERROR] sample suite is missing: $SAMPLE_TEST" >&2
    exit 2
fi

# shellcheck source=docker/scripts/inspect_object.sh
source "$SCRIPT_DIR/inspect_object.sh"

WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT
cp -r "$FIRMWARE_DIR" "$WORK_DIR/firmware"

echo "=== Compiling ghost_protocol.c with the graded flags ==="
if ! gcc -std=c17 -O2 -Wall -Wextra -Werror \
        -I "$WORK_DIR/firmware/include" \
        -c "$WORK_DIR/firmware/ghost_protocol.c" \
        -o "$WORK_DIR/ghost_protocol.o"; then
    echo "[FAIL] ghost_protocol.c did not compile" >&2
    exit 1
fi

echo "=== Inspecting the participant object ==="
if ! inspect_participant_object "$WORK_DIR/ghost_protocol.o" "$WORK_DIR/firmware"; then
    echo "[FAIL] protocol suite refused; fix the reason above and run check again" >&2
    exit 1
fi

echo "=== Building and running the sample suite ==="
gcc -std=c17 -O2 -Wall -Wextra -Werror \
    -I "$WORK_DIR/firmware/include" \
    "$WORK_DIR/ghost_protocol.o" \
    "$SAMPLE_TEST" \
    -o "$WORK_DIR/test_protocol"
"$WORK_DIR/test_protocol"
echo "[OK] check passed: the object inspection accepted the file and the sample suite passed"