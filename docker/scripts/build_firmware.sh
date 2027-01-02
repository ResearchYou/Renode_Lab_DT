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
SUITE_DIR="$(dirname "$TEST_FILE")"
SOURCE_SNAPSHOT_DIR="$BUILD_DIR/participant-source"

if ! [[ "$TAG_COUNT" =~ ^[0-9]+$ ]] || (( TAG_COUNT < 2 || TAG_COUNT > 64 )); then
    echo "[ERROR] TAG_COUNT must be an integer from 2 through 64" >&2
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

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

mkdir -p "$BUILD_DIR" "$OUTPUT_DIR"
if [ "$(id -u)" -eq 0 ]; then
    # The participant's user must not read the gateway build, which contains the
    # reference object, nor replace a file in the output directory.
    chmod go-rwx "$BUILD_DIR"
    chmod -R go-w "$OUTPUT_DIR"
fi
rm -rf "$BUILD_DIR/tag" "$BUILD_DIR/gateway" "$BUILD_DIR/protocol-tests" \
    "$SOURCE_SNAPSHOT_DIR"
mkdir -p "$SOURCE_SNAPSHOT_DIR"
cp -a "$FIRMWARE_DIR/." "$SOURCE_SNAPSHOT_DIR/"
# The build host and cluster can temporarily disagree after a power outage.
# Build from a writable snapshot whose timestamps use the runner clock, so
# future mtimes from the image or PVC cannot make Ninja re-run CMake forever.
find "$SOURCE_SNAPSHOT_DIR" -depth -exec touch -- {} +
FIRMWARE_DIR="$SOURCE_SNAPSHOT_DIR"
# Names the source this run judged; tests/mutations compares it with the row's tree.
echo "[INFO] ghost_protocol.c sha256=$(sha256sum <"$FIRMWARE_DIR/ghost_protocol.c" | cut -d' ' -f1)"

mkdir -p "$BUILD_DIR/protocol-tests"
rm -f "$OUTPUT_DIR/protocol-refused.txt"

# Trusted builds first: nothing of the participant has run yet.
#
# The judge is trusted code only and keeps this script's user. The process with the
# participant's object is its child, runs as another user and answers calls over a
# socket, so nothing it does to its own memory changes a verdict.
if ! gcc -std=gnu17 -O2 -Wall -Wextra -Werror -I "$SEED_DIR/include" \
        "$TEST_FILE" "$SUITE_DIR/suite_judge.c" -o "$BUILD_DIR/protocol-tests/suite_judge"; then
    echo "the trusted protocol suite did not build" \
        | tee "$OUTPUT_DIR/infrastructure-error.txt" >&2
    exit 3
fi

TAG_ID_BASE=$((SECTOR_INDEX * TAG_COUNT))
# The image holds the gateway built for the default sector and fleet (docker/Dockerfile).
PREBUILT_GATEWAY="$GATEWAY_DIR-prebuilt/zephyr.elf"
if (( TAG_COUNT == 6 && SECTOR_INDEX == 0 )) && [ -s "$PREBUILT_GATEWAY" ]; then
    echo "=== Taking the trusted observer gateway firmware from the image ==="
    mkdir -p "$BUILD_DIR/gateway/zephyr"
    cp "$PREBUILT_GATEWAY" "$BUILD_DIR/gateway/zephyr/zephyr.elf"
else
    echo "=== Building trusted observer gateway firmware ==="
    # The gateway contains no participant code, so a failure here is the harness's.
    if ! west build -p always --cmake-only -b nrf52840dk/nrf52840 \
            -d "$BUILD_DIR/gateway" "$GATEWAY_DIR" -- \
            -DGHOST_TAG_COUNT="$TAG_COUNT" \
            -DGHOST_TAG_ID_BASE="$TAG_ID_BASE" \
            -DGHOST_SECTOR="$SECTOR_INDEX" ||
        ! build_after_cmake "$BUILD_DIR/gateway"; then
        echo "the trusted gateway firmware did not build" \
            | tee "$OUTPUT_DIR/infrastructure-error.txt" >&2
        exit 3
    fi
fi

# Everything that compiles or runs the participant's file (participant_build.py).
export BUILD_DIR OUTPUT_DIR SEED_DIR
SUPPORT_DIR="$(dirname "$SUITE_DIR")"
export SUPPORT_DIR
PARTICIPANT_STATUS=0
(cd / && python3 -P "$SCRIPT_DIR/participant_build.py") || PARTICIPANT_STATUS=$?
[ "$PARTICIPANT_STATUS" -eq 0 ] || exit "$PARTICIPANT_STATUS"

test -s "$BUILD_DIR/tag/zephyr/zephyr.elf"
test -s "$BUILD_DIR/gateway/zephyr/zephyr.elf"
echo "=== Firmware builds complete ==="
ls -lh "$BUILD_DIR/tag/zephyr/zephyr.elf" \
       "$BUILD_DIR/gateway/zephyr/zephyr.elf"
