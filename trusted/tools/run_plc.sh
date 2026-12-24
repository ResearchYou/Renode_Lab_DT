#!/usr/bin/env bash
# Build the field node and a PLC firmware tree, run the scenario under Renode, keep the logs.
#
#     trusted/tools/run_plc.sh reference/firmware full 30 /tmp/plc
#
# The field node is built first, as root, before any participant code runs. Everything that
# reads or runs participant files then does so as uid/gid 65534 in a directory of its own
# (/tmp/plc-user): the participant's host tests run there and stop the run when they fail, then
# the PLC is built there. The trusted side then kills every process of uid 65534 and waits
# until none is left, copies the PLC ELF out, generates the .resc and runs Renode as root in the
# work directory. Each build has its own Zephyr cache (USER_CACHE_DIR). The work directory is
# wiped first, so the firmware tree may be mounted read-only. The participant's host test log
# is left in <work>.host_tests.log (root-owned) for the entrypoint.
#
# Exit status: 1 when the participant's firmware fails its build or the frame-layer test, 3 when
# the platform failed (the trusted build, the clean-up, Renode); <work>.platform_error then holds
# one line of text, and the run says nothing about the firmware.
set -euo pipefail

if [ "$#" -ne 4 ]; then
    echo "usage: run_plc.sh <plc_dir> <faults none|core|full> <seconds> <work>" >&2
    exit 2
fi
PLC_DIR="$(cd "$1" && pwd)"
FAULTS="$2"
SECONDS_RUN="$3"
WORK="$4"
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
WEST="${WEST_PYTHON:-west}"
PHASE_MS="${AQL_PHASE_MS:-0}"
case "$PHASE_MS" in
    ''|*[!0-9]*)
        echo "AQL_PHASE_MS must be a non-negative integer: $PHASE_MS" >&2
        exit 2
        ;;
esac
if [ "$PHASE_MS" -gt 60000 ]; then
    echo "AQL_PHASE_MS must be at most 60000: $PHASE_MS" >&2
    exit 2
fi
platform_error() {
    echo "platform error: $1" >&2
    mkdir -p "$(dirname "$WORK")"
    printf '%s\n' "$1" >"$WORK.platform_error"
    exit 3
}
USER_DIR=/tmp/plc-user
UNTRUSTED_UID=65534
UNTRUSTED_GID=65534
# Root writes what participant processes print. The files are outside every directory those
# processes can write: a symlink left in their place would make root overwrite its target.
HOST_LOG="$WORK.host_tests.log"
PLC_LOG="$WORK.plc_build.log"

case "$FAULTS" in
none | core | full) ;;
*)
    echo "faults must be none, core or full: $FAULTS" >&2
    exit 2
    ;;
esac

# Run one shell command as nobody, in its own home, with nothing from root's environment.
as_user() {
    (cd "$USER_DIR/run" && exec env -i \
        HOME="$USER_DIR/home" \
        PATH="/opt/zephyr-venv/bin:/usr/local/bin:/usr/bin:/bin" \
        ZEPHYR_BASE="${ZEPHYR_BASE:-/opt/zephyrproject/zephyr}" \
        ZEPHYR_TOOLCHAIN_VARIANT="${ZEPHYR_TOOLCHAIN_VARIANT:-zephyr}" \
        ZEPHYR_SDK_INSTALL_DIR="${ZEPHYR_SDK_INSTALL_DIR:-/opt/zephyr-sdk}" \
        setpriv --reuid="$UNTRUSTED_UID" --regid="$UNTRUSTED_GID" --clear-groups \
        /bin/bash -c "$1")
}

# Kill every process of the unprivileged uid and wait until none is left. pgrep -u scans
# every process, so a background process the participant left in its own session is killed
# too. Returns non-zero if a process of that uid survives.
kill_user_procs() {
    local sig pid tries
    for sig in TERM KILL; do
        tries=0
        pkill -"$sig" -u "$UNTRUSTED_UID" 2>/dev/null || true
        while pgrep -u "$UNTRUSTED_UID" >/dev/null 2>&1; do
            if [ "$tries" -ge 50 ]; then
                echo "processes of uid $UNTRUSTED_UID still running after SIG$sig:" >&2
                ps -o pid,uid,stat,cmd -u "$UNTRUSTED_UID" >&2 || true
                return 1
            fi
            for pid in $(pgrep -u "$UNTRUSTED_UID" 2>/dev/null || true); do
                kill -"$sig" "$pid" 2>/dev/null || true
            done
            tries=$((tries + 1))
            sleep 0.1
        done
    done
    return 0
}

# --- Trusted build first: the field node is built as root before any participant code runs.
# Each build passes its own USER_CACHE_DIR (Zephyr's toolchain capability cache): left alone,
# both fall back to the shared /opt/zephyrproject/zephyr/.cache, so a participant build could
# poison what a trusted build reads, and a root build leaves files there that uid 65534 cannot
# write. ---
rm -rf "$WORK" "$WORK.host_tests_failed" "$WORK.platform_error"
mkdir -p "$WORK"
cp -r "$TRUSTED/field_node" "$WORK/field_node"
cp -r "$TRUSTED/common" "$WORK/common"

build() {
    local app="$1"
    if ! "$WEST" build -p always -b stm32f4_disco -d "$WORK/$app/build" "$WORK/$app" \
        -- -DUSER_CACHE_DIR="$WORK/zcache" >"$WORK/$app.build.log" 2>&1; then
        echo "build of $app failed:" >&2
        if ! grep -E "error:|undefined reference" "$WORK/$app.build.log" >&2; then
            tail -n 20 "$WORK/$app.build.log" >&2
        fi
        platform_error "the trusted build of $app failed"
    fi
}

build field_node

# --- Untrusted phase: the PLC build and the trusted-native tests run as 65534. ---
rm -rf "$USER_DIR" "$HOST_LOG" "$PLC_LOG"
mkdir -p "$USER_DIR/home/zcache" "$USER_DIR/app" "$USER_DIR/native" "$USER_DIR/run"
cp -r "$PLC_DIR/." "$USER_DIR/app/"
chown -R "$UNTRUSTED_UID:$UNTRUSTED_GID" "$USER_DIR"
# The frame-layer test comes from the trusted tree, root-owned and read-only for 65534: the
# participant's own tests/run.sh is never run.
cp "$TRUSTED/native_test/test_modbus.c" "$USER_DIR/native/test_modbus.c"
chown root:root "$USER_DIR/native" "$USER_DIR/native/test_modbus.c"
chmod 0755 "$USER_DIR/native"
chmod 0644 "$USER_DIR/native/test_modbus.c"

# The trusted gate first: a PLC that fails it is not worth a Renode run.
if ! as_user "cd '$USER_DIR/run' && gcc -std=c11 -Wall -Werror -Wextra -I'$USER_DIR/app/src' '$USER_DIR/native/test_modbus.c' '$USER_DIR/app/src/modbus.c' -o '$USER_DIR/run/test_modbus' && '$USER_DIR/run/test_modbus'" \
        >"$HOST_LOG" 2>&1; then
    kill_user_procs
    # Marker for the entrypoint: the failure is the trusted native test, not the PLC build
    # (field_node.build.log exists after a good trusted build, so it cannot tell them apart).
    cp "$HOST_LOG" "$WORK.host_tests_failed" 2>/dev/null || true
    cat "$HOST_LOG" || true
    echo "native tests of $PLC_DIR failed, not running Renode" >&2
    exit 1
fi
cat "$HOST_LOG" || true

if ! as_user "cd '$USER_DIR/app' && '$WEST' build -p always -b stm32f4_disco -d '$USER_DIR/app/build' '$USER_DIR/app' -- -DUSER_CACHE_DIR='$USER_DIR/home/zcache'" \
        >"$PLC_LOG" 2>&1; then
    kill_user_procs
    echo "build of plc failed:" >&2
    if ! grep -E "error:|undefined reference" "$PLC_LOG" >&2; then
        tail -n 20 "$PLC_LOG" >&2
    fi
    rm -rf "$WORK"
    mkdir -p "$WORK"
    cp "$PLC_LOG" "$WORK/plc.build.log"
    exit 1
fi
# Print the configure-time output of the participant's CMakeLists (the hook's refusals).
grep -E "cmakehook:" "$PLC_LOG" || true
cp "$PLC_LOG" "$WORK/plc.build.log"

# --- Trusted phase: no process of uid 65534 is left alive before anything is copied out. ---
kill_user_procs || platform_error "processes of the PLC build could not be stopped"
plc_elf="$USER_DIR/app/build/zephyr/zephyr.elf"
if [ ! -f "$plc_elf" ] || [ -L "$plc_elf" ]; then
    echo "PLC ELF missing after the unprivileged build: $plc_elf" >&2
    exit 1
fi
cp "$plc_elf" "$WORK/plc.elf"
mkdir -p "$WORK/dump"

"$TOOLS/gen_resc.py" --plc "$WORK/plc.elf" \
    --node "$WORK/field_node/build/zephyr/zephyr.elf" --faults "$FAULTS" --seconds "$SECONDS_RUN" \
    --phase-ms "$PHASE_MS" --level0-mm "${AQL_LEVEL0_MM:-1500}" --storm-ms "${AQL_STORM_MS:-18100}" \
    --out-dir "$WORK/dump" || platform_error "the Renode script could not be written"

set +e
timeout 900 /usr/bin/time -v renode --disable-xwt --console --plain \
    --pid-file "$WORK/renode.pid" "$WORK/dump/aqualine.resc" \
    >"$WORK/renode.out" 2>"$WORK/renode.err"
renode_status=$?
set -e
grep -E "Elapsed \(wall clock\)|Maximum resident" "$WORK/renode.err" | sed 's/^[[:space:]]*//' || true
if [ "$renode_status" -ne 0 ]; then
    echo "renode exited with $renode_status, last output:" >&2
    tail -n 20 "$WORK/renode.err" >&2
    platform_error "Renode exited with $renode_status before the end of the run"
fi
cp "$WORK/dump/n0.log" "$WORK/output-plc.log" 2>/dev/null || true
echo "logs in $WORK/dump"