#!/usr/bin/env bash
set -euo pipefail

TAG_COUNT="${TAG_COUNT:-6}"
SECTOR_INDEX="${SECTOR_INDEX:-0}"
BUILD_DIR="${BUILD_DIR:-/workspace/build}"
OUTPUT_DIR="${OUTPUT_DIR:-/workspace/output}"
FIRMWARE_DIR="${FIRMWARE_DIR:-/workspace/firmware}"
SEED_DIR="${SEED_DIR:-/workspace/firmware_seed}"
GATEWAY_DIR="/workspace/support/gateway"
TEST_FILE="/workspace/support/tests/test_protocol_contract.c"
SOURCE_SNAPSHOT_DIR="$BUILD_DIR/participant-source"

if ! [[ "$TAG_COUNT" =~ ^[0-9]+$ ]] || (( TAG_COUNT < 1 || TAG_COUNT > 64 )); then
    echo "[ERROR] TAG_COUNT must be an integer from 1 through 64" >&2
    exit 2
fi
if ! [[ "$SECTOR_INDEX" =~ ^[0-9]+$ ]]; then
    echo "[ERROR] SECTOR_INDEX must be a non-negative integer" >&2
    exit 2
fi
if [ ! -f "$FIRMWARE_DIR/CMakeLists.txt" ]; then
    echo "[INFO] writable firmware mount is empty; using image seed"
    FIRMWARE_DIR="$SEED_DIR"
fi

CONTRACT_FILES=(CMakeLists.txt prj.conf main.c include/ghost_protocol.h)
CONTRACT_DIFF_LINES=40
# Trailing whitespace is ignored for the hint only; apart from that the file
# can be identical except for a missing final newline, which `cmp` still flags.
contract_gate_differs_only_in_whitespace() {
    python3 - "$1" "$2" <<'PY'
import sys

original, yours = (open(path, "rb").read() for path in sys.argv[1:3])
print(1 if original.rstrip() == yours.rstrip() else 0)
PY
}

# Only ghost_protocol.c is participant-controlled. Keeping the application,
# header, and Zephyr build contract immutable prevents bypassing the protocol
# checks by weakening the broadcaster or changing packet constants. Every
# changed file is reported so one run lists all of them, along with the diff.
contract_changed=0
for contract_file in "${CONTRACT_FILES[@]}"; do
    if cmp -s "$FIRMWARE_DIR/$contract_file" "$SEED_DIR/$contract_file"; then
        continue
    fi
    contract_changed=1
    printf '%s\n' "$contract_file" >>"$OUTPUT_DIR/contract-gate.txt"
    echo "[ERROR] contract file changed: $contract_file" >&2
    echo "[ERROR] only firmware/ghost_protocol.c may change; the files CMakeLists.txt, prj.conf, main.c and include/ghost_protocol.h are compared byte for byte with the originals" >&2
    if [ "$(contract_gate_differs_only_in_whitespace \
            "$SEED_DIR/$contract_file" \
            "$FIRMWARE_DIR/$contract_file")" = 1 ]; then
        echo "[ERROR] the only difference is whitespace or the final newline" \
            >&2
    fi
    echo "[INFO] --- diff for $contract_file (first $CONTRACT_DIFF_LINES lines) ---" \
        >&2
    diff -u --label "original/$contract_file" --label "yours/$contract_file" \
        "$SEED_DIR/$contract_file" "$FIRMWARE_DIR/$contract_file" \
        | head -n "$CONTRACT_DIFF_LINES" >&2 || true
done
if [ "$contract_changed" -ne 0 ]; then
    exit 2
fi

if [ ! -f "$TEST_FILE" ]; then
    echo "[ERROR] immutable protocol contract test is missing: $TEST_FILE" >&2
    exit 2
fi

if find "$FIRMWARE_DIR" -type l -print -quit | grep -q .; then
    echo "[ERROR] symbolic links are not allowed in participant firmware" >&2
    exit 2
fi

export ZEPHYR_BASE="${ZEPHYR_BASE:-/opt/zephyrproject/zephyr}"
export ZEPHYR_TOOLCHAIN_VARIANT="${ZEPHYR_TOOLCHAIN_VARIANT:-zephyr}"
export ZEPHYR_SDK_INSTALL_DIR="${ZEPHYR_SDK_INSTALL_DIR:-/opt/zephyr-sdk}"
export PATH="/opt/zephyr-venv/bin:$PATH"

build_after_cmake() {
    local build_dir="$1"
    local runner_epoch latest_epoch latest_input input_path input_epoch

    runner_epoch="$(date +%s)"
    latest_epoch="$runner_epoch"
    latest_input="runner clock"

    while IFS= read -r input_path; do
        if [[ "$input_path" != /* ]]; then
            input_path="$build_dir/$input_path"
        fi
        if [ -e "$input_path" ]; then
            input_epoch="$(stat -c %Y -- "$input_path")"
            if (( input_epoch > latest_epoch )); then
                latest_epoch="$input_epoch"
                latest_input="$input_path"
            fi
        fi
    done < <(ninja -C "$build_dir" -t inputs build.ninja 2>/dev/null)

    # Ninja regenerates CMake forever when an image was built on a host whose
    # clock is ahead of the cluster. Keep the generated manifest one second
    # newer than its newest declared CMake input, without rewriting the SDK.
    touch -d "@$((latest_epoch + 1))" "$build_dir/build.ninja"
    if (( latest_epoch > runner_epoch )); then
        echo "[INFO] clock skew guarded for CMake input: $latest_input"
    fi
    ninja -C "$build_dir"
}

mkdir -p "$BUILD_DIR" "$OUTPUT_DIR"
rm -rf "$BUILD_DIR/tag" "$BUILD_DIR/gateway" "$BUILD_DIR/protocol-tests" \
    "$SOURCE_SNAPSHOT_DIR"
mkdir -p "$SOURCE_SNAPSHOT_DIR"
cp -a "$FIRMWARE_DIR/." "$SOURCE_SNAPSHOT_DIR/"
# The build host and cluster can temporarily disagree after a power outage.
# Build from a writable snapshot whose timestamps use the runner clock, so
# future mtimes from the image or PVC cannot make Ninja re-run CMake forever.
find "$SOURCE_SNAPSHOT_DIR" -depth -exec touch -- {} +
FIRMWARE_DIR="$SOURCE_SNAPSHOT_DIR"

mkdir -p "$BUILD_DIR/protocol-tests"

echo "=== Host known-answer and tamper tests ==="
set +e
gcc -std=c17 -O2 -Wall -Wextra -Werror \
    -I "$FIRMWARE_DIR/include" \
    "$FIRMWARE_DIR/ghost_protocol.c" \
    "$TEST_FILE" \
    -o "$BUILD_DIR/protocol-tests/test_protocol" \
    >"$OUTPUT_DIR/protocol-build.log" 2>&1
HOST_BUILD_STATUS=$?
if [ "$HOST_BUILD_STATUS" -eq 0 ]; then
    "$BUILD_DIR/protocol-tests/test_protocol" \
        >"$OUTPUT_DIR/protocol-tests.log" 2>&1
    PROTOCOL_STATUS=$?
else
    cp "$OUTPUT_DIR/protocol-build.log" "$OUTPUT_DIR/protocol-tests.log"
    PROTOCOL_STATUS=$HOST_BUILD_STATUS
fi
set -e
printf '%s\n' "$PROTOCOL_STATUS" >"$OUTPUT_DIR/protocol-tests.status"
# gcc and a failing suite both exit 1; this file tells the validator which one it was.
printf '%s\n' "$HOST_BUILD_STATUS" >"$OUTPUT_DIR/protocol-build.status"
cat "$OUTPUT_DIR/protocol-tests.log"

if [ "$HOST_BUILD_STATUS" -ne 0 ]; then
    echo "[FAIL] protocol contract tests did not compile; skipping firmware build and Renode"
    exit 1
fi
if [ "$PROTOCOL_STATUS" -ne 0 ]; then
    if [ "${GHOSTTAG_TWIN_AFTER_SUITE_FAIL:-1}" = "0" ]; then
        echo "[FAIL] protocol contract tests failed; skipping firmware build and Renode"
        echo "the protocol suite failed (GHOSTTAG_TWIN_AFTER_SUITE_FAIL=0)" >"$OUTPUT_DIR/twin-skipped.txt"
        exit 1
    fi
    # A journal bug must not hide rotation or replay problems, so the twin
    # still runs; validate_swarm.py keeps the run failed.
    echo "[FAIL] protocol contract tests failed; the twin still runs so you can see the fleet, but this run cannot pass"
fi

echo "=== Building participant nRF52840 tag firmware (Zephyr) ==="
west build -p always --cmake-only -b nrf52840dk/nrf52840 \
    -d "$BUILD_DIR/tag" "$FIRMWARE_DIR"
build_after_cmake "$BUILD_DIR/tag"

TAG_ID_BASE=$((SECTOR_INDEX * TAG_COUNT))
echo "=== Building trusted observer gateway firmware ==="
west build -p always --cmake-only -b nrf52840dk/nrf52840 \
    -d "$BUILD_DIR/gateway" "$GATEWAY_DIR" -- \
    -DGHOST_TAG_COUNT="$TAG_COUNT" \
    -DGHOST_TAG_ID_BASE="$TAG_ID_BASE" \
    -DGHOST_SECTOR="$SECTOR_INDEX"
build_after_cmake "$BUILD_DIR/gateway"

test -s "$BUILD_DIR/tag/zephyr/zephyr.elf"
test -s "$BUILD_DIR/gateway/zephyr/zephyr.elf"
touch "$OUTPUT_DIR/firmware-built.txt"
echo "=== Firmware builds complete ==="
ls -lh "$BUILD_DIR/tag/zephyr/zephyr.elf" \
       "$BUILD_DIR/gateway/zephyr/zephyr.elf"
