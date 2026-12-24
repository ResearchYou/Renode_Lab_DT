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
SUITE_SECONDS=300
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

# Inspect the participant object before linking. A constructor, a function
# pointer in .init_array, or a local memcmp would otherwise run without being
# called or hide a failed check. The rules live in inspect_object.sh, shared
# with the local check.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=docker/scripts/inspect_object.sh
source "$SCRIPT_DIR/inspect_object.sh"

# Graded build keeps the reason in the output directory for the validator.
protocol_refuse() {
    echo "[ERROR] protocol suite refused: $1" >&2
    printf '%s\n' "$1" >"$OUTPUT_DIR/protocol-refused.txt"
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
# Names the source this run judged; tests/mutations compares it with the row's tree.
echo "[INFO] ghost_protocol.c sha256=$(sha256sum <"$FIRMWARE_DIR/ghost_protocol.c" | cut -d' ' -f1)"

mkdir -p "$BUILD_DIR/protocol-tests"
rm -f "$OUTPUT_DIR/protocol-refused.txt"

# The participant host compile, inspection and code run as uid/gid 65534 on a
# 65534-owned copy. As root, an `#include "/workspace/..."` in ghost_protocol.c
# reads a root-only file; as 65534 it gets EACCES, like the tag build.
HOST_USER_DIR="${GHOSTTAG_HOST_USER_DIR:-/tmp/ghosttag-host-user}"
rm -rf "$HOST_USER_DIR"
HOST_DIR="$HOST_USER_DIR"
mkdir -p "$HOST_DIR/firmware" "$HOST_DIR/tests" "$HOST_DIR/tmp"
cp -R "$FIRMWARE_DIR/." "$HOST_DIR/firmware/"
# The host compile reads ghost_protocol.c and its header as 65534; a file it
# includes from outside the participant tree is read with 65534's rights.
cp -R "$FIRMWARE_DIR/." "$HOST_DIR/host/"
cp -- "$SUITE_DIR/suite_child.c" "$SUITE_DIR/suite_channel.h" "$HOST_DIR/tests/"
cp -- "$SCRIPT_DIR/inspect_object.sh" "$HOST_DIR/tests/inspect_object.sh"
chmod 0755 "$HOST_DIR/tests/inspect_object.sh" 2>/dev/null || true
chmod 0644 "$HOST_DIR/tests/"* 2>/dev/null || true
# Only root can hand the tree to 65534; the unit tests run without root.
give_to_host_user() {
    [ "$(id -u)" -ne 0 ] || chown -R 65534:65534 "$1"
}
give_to_host_user "$HOST_USER_DIR"

as_host_user() {
    env -i \
        HOME="$HOST_DIR" \
        TMPDIR="$HOST_DIR/tmp" \
        GHOSTTAG_HOST_DIR="$HOST_DIR" \
        PATH="$PATH" \
        /bin/bash -c "$1"
}

# GHOSTTAG_HOST_AS_ROOT=1 (pytest with a root-owned tmp_path) drops setpriv.
if [ "${GHOSTTAG_HOST_AS_ROOT:-0}" = "1" ]; then
    as_host_setuid() { as_host_user "$1"; }
else
    as_host_setuid() {
        (exec env -i HOME="$HOST_DIR" TMPDIR="$HOST_DIR/tmp" PATH="$PATH" \
            setpriv --reuid=65534 --regid=65534 --clear-groups \
            /bin/bash -c "$1")
    }
fi

echo "=== Host known-answer and tamper tests (uid 65534) ==="
set +e
AS_HOST_SCRIPT="$HOST_DIR/tests/host_protocol_tests.sh"
cat >"$AS_HOST_SCRIPT" <<'HOSTSCRIPT'
#!/usr/bin/env bash
set +e
HOST_DIR="$1"
OUT="$2"
FIRMWARE_HOST_DIR="$HOST_DIR/host"
TMP="$HOST_DIR/tmp"
log="$TMP/protocol-build.log"
source "$HOST_DIR/tests/inspect_object.sh"
gcc -std=c17 -O2 -Wall -Wextra -Werror \
    -I "$FIRMWARE_HOST_DIR/include" \
    -c "$FIRMWARE_HOST_DIR/ghost_protocol.c" \
    -o "$TMP/ghost_protocol.o" \
    >"$log" 2>&1
status=$?
refused=0
if [ "$status" -eq 0 ]; then
    REFUSAL_STATUS=0
    inspect_participant_object "$TMP/ghost_protocol.o" "$FIRMWARE_HOST_DIR" \
        >>"$log" 2>&1 || REFUSAL_STATUS=$?
    if [ "$REFUSAL_STATUS" -ne 0 ]; then
        refused=1
        status=1
        touch "$TMP/refused"
    fi
fi
if [ "$refused" -eq 0 ] && [ "$status" -eq 0 ]; then
    gcc -std=gnu17 -O2 -Wall -Wextra -Werror \
        -I "$FIRMWARE_HOST_DIR/include" \
        "$TMP/ghost_protocol.o" \
        "$HOST_DIR/tests/suite_child.c" \
        -o "$OUT/suite_child" \
        >>"$log" 2>&1
    status=$?
fi
cp "$log" "$OUT/protocol-build.log"
[ -f "$TMP/refused" ] && echo 1 >"$OUT/protocol-refused.flag"
echo "$status" >"$OUT/build-status"
exit 0
HOSTSCRIPT
chmod 0755 "$AS_HOST_SCRIPT"
give_to_host_user "$HOST_USER_DIR"
HOST_OUT="$OUTPUT_DIR/host-tests"
rm -rf "$HOST_OUT"
mkdir -p "$HOST_OUT"
give_to_host_user "$HOST_OUT"
as_host_setuid "$AS_HOST_SCRIPT $HOST_DIR $HOST_OUT" >/dev/null 2>&1
HOST_BUILD_STATUS=1
REFUSED=0
PROTOCOL_STATUS=1
if [ -f "$HOST_OUT/protocol-refused.flag" ]; then
    REFUSED=1
fi
if [ -f "$HOST_OUT/build-status" ]; then
    HOST_BUILD_STATUS="$(cat "$HOST_OUT/build-status")"
    cp "$HOST_OUT/protocol-build.log" "$OUTPUT_DIR/protocol-build.log"
fi
if [ "$HOST_BUILD_STATUS" -eq 0 ]; then
    # The judge is trusted code only and keeps this script's user. The process
    # with the participant's object is its child, runs as 65534 and answers calls
    # over a socket, so nothing it does to its own memory changes a verdict.
    JUDGE_DIR="$BUILD_DIR/protocol-tests"
    if ! gcc -std=gnu17 -O2 -Wall -Wextra -Werror -I "$SEED_DIR/include" \
            "$TEST_FILE" "$SUITE_DIR/suite_judge.c" -o "$JUDGE_DIR/suite_judge"; then
        echo "the trusted protocol suite did not build" \
            | tee "$OUTPUT_DIR/infrastructure-error.txt" >&2
        exit 3
    fi
    cp -- "$HOST_OUT/suite_child" "$JUDGE_DIR/suite_child"
    chmod 0755 "$JUDGE_DIR/suite_child"
    CHILD_COMMAND=(env -i "$JUDGE_DIR/suite_child")
    if [ "${GHOSTTAG_HOST_AS_ROOT:-0}" != "1" ]; then
        CHILD_COMMAND=(setpriv --reuid=65534 --regid=65534 --clear-groups
            --no-new-privs "${CHILD_COMMAND[@]}")
    fi
    GHOSTTAG_LEVEL="${GHOSTTAG_LEVEL:-3}" timeout -k 5 "$SUITE_SECONDS" "$JUDGE_DIR/suite_judge" "${CHILD_COMMAND[@]}" \
        >"$OUTPUT_DIR/protocol-tests.log" 2>&1
    PROTOCOL_STATUS=$?
    if [ "$PROTOCOL_STATUS" -eq 124 ] || [ "$PROTOCOL_STATUS" -eq 137 ]; then
        echo "[suite] the suite did not finish in $SUITE_SECONDS s and was stopped" \
            >>"$OUTPUT_DIR/protocol-tests.log"
    elif [ "$PROTOCOL_STATUS" -eq 70 ] || [ "$PROTOCOL_STATUS" -eq 2 ]; then
        echo "the trusted protocol suite could not start its child process" \
            | tee "$OUTPUT_DIR/infrastructure-error.txt" >&2
    fi
    # Nothing the participant's code started may outlive the suite.
    if [ "$(id -u)" -eq 0 ] && [ "${GHOSTTAG_HOST_AS_ROOT:-0}" != "1" ]; then
        setpriv --reuid=65534 --regid=65534 --clear-groups bash -c 'kill -KILL -1' 2>/dev/null
    fi
else
    sed 's/^/[suite] /' "$OUTPUT_DIR/protocol-build.log" >"$OUTPUT_DIR/protocol-tests.log"
fi
rm -rf "$HOST_OUT"
rm -rf "$HOST_USER_DIR"
set -e
if [ "$REFUSED" -ne 0 ]; then
    protocol_refuse "$(grep -m1 'protocol suite refused: ' "$OUTPUT_DIR/protocol-build.log" | sed 's/.*protocol suite refused: //')"
fi
printf '%s\n' "$PROTOCOL_STATUS" >"$OUTPUT_DIR/protocol-tests.status"
printf '%s\n' "$HOST_BUILD_STATUS" >"$OUTPUT_DIR/protocol-build.status"
cat "$OUTPUT_DIR/protocol-tests.log"

if [ "$REFUSED" -ne 0 ]; then
    echo "[FAIL] protocol contract tests refused: $(cat "$OUTPUT_DIR/protocol-refused.txt"); skipping firmware build and Renode"
    exit 1
fi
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

TAG_ID_BASE=$((SECTOR_INDEX * TAG_COUNT))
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

# The participant tree is compiled as uid/gid 65534 on a copy, with its own
# Zephyr user cache, so a malicious CMake hook, compiler plugin or cache entry
# of the tag build cannot touch the trusted trees or the gateway build. The
# build directory is an empty directory created by root; west and ninja fill
# it, so the script can create it even when a parent (TMPDIR) is not 1777.
echo "=== Building participant nRF52840 tag firmware (Zephyr) ==="
TAG_USER_DIR="/tmp/ghosttag-user"
rm -rf "$TAG_USER_DIR"
mkdir -p "$TAG_USER_DIR/home" "$TAG_USER_DIR/cache" "$TAG_USER_DIR/tag" \
    "$TAG_USER_DIR/zephyr-cache"
cp -R "$FIRMWARE_DIR/." "$TAG_USER_DIR/firmware/"
chown -R 65534:65534 "$TAG_USER_DIR"

as_tag_user() {
    (cd "$TAG_USER_DIR/firmware" && exec env -i \
        HOME="$TAG_USER_DIR/home" \
        USER_CACHE_DIR="$TAG_USER_DIR/zephyr-cache" \
        XDG_CACHE_HOME="$TAG_USER_DIR/cache" \
        ZEPHYR_BASE="$ZEPHYR_BASE" \
        ZEPHYR_TOOLCHAIN_VARIANT="$ZEPHYR_TOOLCHAIN_VARIANT" \
        ZEPHYR_SDK_INSTALL_DIR="$ZEPHYR_SDK_INSTALL_DIR" \
        PATH="$PATH" \
        setpriv --reuid=65534 --regid=65534 --clear-groups \
        /bin/bash -c "$1")
}

# Kill every process of uid 65534 and wait until none is left. pgrep -u scans
# every process, so a background process the participant left in its own
# session is killed too.
kill_tag_procs() {
    local sig pid tries
    for sig in TERM KILL; do
        tries=0
        pkill -"$sig" -u 65534 2>/dev/null || true
        while pgrep -u 65534 >/dev/null 2>&1; do
            if [ "$tries" -ge 50 ]; then
                echo "processes of uid 65534 still running after SIG$sig:" >&2
                ps -o pid,uid,stat,cmd -u 65534 >&2 || true
                return 1
            fi
            for pid in $(pgrep -u 65534 2>/dev/null || true); do
                kill -"$sig" "$pid" 2>/dev/null || true
            done
            tries=$((tries + 1))
            sleep 0.1
        done
    done
    return 0
}

if ! as_tag_user "west build -p always --cmake-only -b nrf52840dk/nrf52840 -d '$TAG_USER_DIR/tag' '$TAG_USER_DIR/firmware'" \
        >"$TAG_USER_DIR/build.log" 2>&1 ||
    ! as_tag_user "ninja -C '$TAG_USER_DIR/tag'" >>"$TAG_USER_DIR/build.log" 2>&1; then
    kill_tag_procs || true
    cat "$TAG_USER_DIR/build.log"
    echo "[FAIL] participant firmware build failed" >&2
    exit 1
fi
kill_tag_procs

# The host inspection above saw the x86 object.  Inspect the object that runs on
# the tag as well, before Renode starts.
TAG_OBJECT="$TAG_USER_DIR/tag/CMakeFiles/app.dir/ghost_protocol.c.obj"
TAG_PREPROCESSED="$TAG_USER_DIR/ghost_protocol.i"
TAG_TOOLS="$(find "$ZEPHYR_SDK_INSTALL_DIR" -name arm-zephyr-eabi-nm -type f -print -quit)"
TAG_TOOLS="${TAG_TOOLS%nm}"
if [ -z "$TAG_TOOLS" ] || [ ! -f "$TAG_OBJECT" ] ||
    ! as_tag_user "python3 '$SCRIPT_DIR/preprocess_tag_source.py' '$TAG_USER_DIR/tag/compile_commands.json' '$TAG_PREPROCESSED'"; then
    echo "the tag object could not be inspected" \
        | tee "$OUTPUT_DIR/infrastructure-error.txt" >&2
    exit 3
fi
if ! inspect_tag_object "$TAG_OBJECT" "$TAG_USER_DIR/firmware" \
        "$TAG_PREPROCESSED" "$TAG_TOOLS"; then
    echo "the tag object was refused" >"$OUTPUT_DIR/twin-skipped.txt"
    echo "[FAIL] tag object refused: $(cat "$OUTPUT_DIR/protocol-refused.txt"); skipping Renode"
    exit 1
fi

TAG_ELF="$TAG_USER_DIR/tag/zephyr/zephyr.elf"
if [ -L "$TAG_ELF" ] || [ ! -f "$TAG_ELF" ]; then
    echo "[FAIL] tag zephyr.elf missing or not a regular file: $TAG_ELF" >&2
    exit 1
fi
if [ "$(head -c 4 -- "$TAG_ELF" | od -An -tx1 | tr -d ' \n')" != "7f454c46" ]; then
    echo "[FAIL] tag zephyr.elf is not an ELF file" >&2
    exit 1
fi
mkdir -p "$BUILD_DIR/tag/zephyr"
rm -f "$BUILD_DIR/tag/zephyr/zephyr.elf"
cp -- "$TAG_ELF" "$BUILD_DIR/tag/zephyr/zephyr.elf"
chown root:root "$BUILD_DIR/tag/zephyr/zephyr.elf"
chmod 0644 "$BUILD_DIR/tag/zephyr/zephyr.elf"
rm -rf "$TAG_USER_DIR"

test -s "$BUILD_DIR/tag/zephyr/zephyr.elf"
test -s "$BUILD_DIR/gateway/zephyr/zephyr.elf"
touch "$OUTPUT_DIR/firmware-built.txt"
echo "=== Firmware builds complete ==="
ls -lh "$BUILD_DIR/tag/zephyr/zephyr.elf" \
       "$BUILD_DIR/gateway/zephyr/zephyr.elf"
