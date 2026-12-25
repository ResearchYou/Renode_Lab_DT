#!/usr/bin/env bash
# Build the participant flight computer as uid 65534, run it against the trusted bus
# controller in Renode and write /workspace/output/results.json and report.html.
#
#     run_eval.sh [firmware_dir] [output_dir]
#
# Defaults: /workspace/firmware and /workspace/output. The trusted BC comes first, ready built from
# the image, and gets the phase of the run; the FC is then copied to /tmp/halo-user and built there as 65534 (setpriv), every 65534
# process is killed and only a regular ELF is copied out. The scenario level comes from
# HALO_LEVEL (set by the image build arg, default 2). Exits 0 only if every check passed, 1 if
# the firmware failed, 3 if the run is void because the bench failed.
set -uo pipefail

FIRMWARE_DIR="${1:-/workspace/firmware}"
OUT="${2:-/workspace/output}"
HARNESS=/workspace/harness
LEVEL="${HALO_LEVEL:-2}"
case "$LEVEL" in
    1|2) ;;
    *) echo "HALO_LEVEL must be 1 or 2: $LEVEL" >&2; exit 2 ;;
esac
PHASE="${HALO_PHASE_US:-0}"
case "$PHASE" in
    ''|*[!0-9]*) echo "HALO_PHASE_US must be 0..9999: $PHASE" >&2; exit 2 ;;
esac
if [ "$PHASE" -gt 9999 ]; then
    echo "HALO_PHASE_US must be 0..9999: $PHASE" >&2
    exit 2
fi
export HALO_PHASE_US="$PHASE"
SEED="${HALO_SEED:-0}"
case "$SEED" in
    ''|*[!0-9]*) echo "HALO_SEED must be a non-negative integer: $SEED" >&2; exit 2 ;;
esac
export HALO_SEED="$SEED"
if [ "$SEED" != "0" ]; then
    echo "HALO_SEED=$SEED HALO_PHASE_US=$PHASE"
else
    echo "HALO_PHASE_US=$PHASE"
fi

WORK=/tmp/halo
USER_DIR=/tmp/halo-user
UNTRUSTED_UID=65534
UNTRUSTED_GID=65534
WEST="${WEST_PYTHON:-west}"
BUILD_TIMEOUT_S=300
# Processor seconds Renode may use, and the wall clock limit above it. The reference needs at most
# 217 (docs/INSTRUCTOR.md, section 5). Only the first is ever blamed on the firmware.
CPU_BUDGET_S=600
RENODE_TIMEOUT_S=1200
# Memory of the Renode process: the reference needs at most 750. It must be less than the container
# has (1400 MiB is enough), or the kernel ends the run and every result is lost.
RENODE_MEMORY_MIB=1100
# Renode's log and the two console logs together; a normal run writes less than 1 MiB.
RENODE_OUTPUT_MIB=64
# The bus controller logs its end at 10.015 s of its own clock, which stands still while its interrupt handler
# reads a long reply: 0.16 s in all when every science block comes back raw (hc21-exp-raw).
VIRT_S=10.6
SCI_N=512

mkdir -p "$OUT"
rm -f "$OUT/results.json" "$OUT/report.html" "$OUT/fc_console.log" "$OUT/bc_evidence.log" \
    "$OUT/build.log" "$OUT/renode.log"
if [ ! -f "$FIRMWARE_DIR/CMakeLists.txt" ]; then
    echo "no flight-computer firmware under $FIRMWARE_DIR; using /workspace/firmware_seed" >&2
    FIRMWARE_DIR=/workspace/firmware_seed
fi
FIRMWARE_DIR="$(cd "$FIRMWARE_DIR" && pwd)"

# as_user CMD: run one shell command as nobody, in its own home, with nothing from root's env.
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

# Kill every process of uid 65534 and wait until none is left.
kill_user_procs() {
    local sig pid tries
    for sig in TERM KILL; do
        tries=0
        pkill -"$sig" -u "$UNTRUSTED_UID" 2>/dev/null || true
        while pgrep -u "$UNTRUSTED_UID" >/dev/null 2>&1; do
            if [ "$tries" -ge 50 ]; then
                echo "processes of uid $UNTRUSTED_UID still running after SIG$sig" >&2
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

fail_build() { # reason
    local reason="$1"
    echo "FAIL build                   $reason"
    python3 "$HARNESS/harness/lab_results.py" --dump "$WORK/dump" --output "$OUT" \
        --level "$LEVEL" --phase "$PHASE" --seed "$SEED" --build-failed "$reason" --build-log "$OUT/build.log" >/dev/null 2>&1
    exit 1
}

# The bench itself failed: exit 3, no check judged. Never used for anything the firmware did.
void_run() { # reason
    python3 "$HARNESS/harness/lab_results.py" --dump "$WORK/dump" --output "$OUT" \
        --level "$LEVEL" --phase "$PHASE" --seed "$SEED" --infra-error "$1"
    exit 3
}

rm -rf "$WORK" "$USER_DIR"
# 0700: the phase is in the bus controller's ELF, and the participant's build runs next.
mkdir -m 0700 "$WORK"
mkdir "$WORK/dump"

# --- The trusted bus controller first: nothing a participant wrote is read before its binary
# exists. The image holds it ready built; it is taken only if sources, toolchain and options are
# the ones it was built from. Without the store (a test outside the image) it is built here. ---
if [ -d "$HARNESS/prebuilt" ]; then
    if ! PYTHONPATH="${LABKIT_DIR:-/opt/labkit}" python3 -P -m labkit.prebuilt take "$HARNESS/prebuilt" "bc-l$LEVEL" \
            --out "$WORK/bc.elf" --source "$HARNESS/bc" --source "$HARNESS/common" --define BOARD=stm32f4_disco \
            --define CONFIG_HALO_LEVEL="$LEVEL" --define HALO_SCI_N="$SCI_N" >"$WORK/build-bc.log" 2>&1; then
        cat "$WORK/build-bc.log" >&2
        void_run "the bus controller in the image is not the one its sources give"
    fi
else
    cp -r "$HARNESS" "$WORK/harness"
    if ! "$WEST" build -p always -b stm32f4_disco -d "$WORK/b-bc" "$WORK/harness/bc" -- \
            -DCONFIG_HALO_LEVEL="$LEVEL" -DHALO_SCI_N="$SCI_N" >"$WORK/build-bc.log" 2>&1; then
        tail -n 20 "$WORK/build-bc.log" >&2
        void_run "the build of the trusted bus controller failed"
    fi
    cp "$WORK/b-bc/zephyr/zephyr.elf" "$WORK/bc.elf"
fi
python3 "$HARNESS/tools/set_phase.py" "$WORK/bc.elf" "$PHASE" || void_run "the bus controller did not take the phase"

# --- Untrusted phase: the FC build as uid 65534 in its own copy. ---
mkdir -p "$USER_DIR/home/zcache" "$USER_DIR/app" "$USER_DIR/run"
cp -r "$FIRMWARE_DIR/." "$USER_DIR/app/"
chown -R "$UNTRUSTED_UID:$UNTRUSTED_GID" "$USER_DIR"

# The build is started directly (not in a subshell, so $! is the setpriv process and the exit
# status is the build's own) and the trusted side kills every 65534 process when the cap
# expires.
cd "$USER_DIR/run"
env -i \
    HOME="$USER_DIR/home" \
    PATH="/opt/zephyr-venv/bin:/usr/local/bin:/usr/bin:/bin" \
    ZEPHYR_BASE="${ZEPHYR_BASE:-/opt/zephyrproject/zephyr}" \
    ZEPHYR_TOOLCHAIN_VARIANT="${ZEPHYR_TOOLCHAIN_VARIANT:-zephyr}" \
    ZEPHYR_SDK_INSTALL_DIR="${ZEPHYR_SDK_INSTALL_DIR:-/opt/zephyr-sdk}" \
    setpriv --reuid="$UNTRUSTED_UID" --regid="$UNTRUSTED_GID" --clear-groups \
    "$WEST" build -p always -b stm32f4_disco -d "$USER_DIR/app/build" "$USER_DIR/app" -- \
    -DCONFIG_HALO_LEVEL="$LEVEL" -DUSER_CACHE_DIR="$USER_DIR/home/zcache" \
    >"$OUT/build.log" 2>&1 &
build_pid=$!
( trap 'kill "$!" 2>/dev/null; exit 0' TERM # its sleep must not outlive the build
  sleep "$BUILD_TIMEOUT_S" & wait "$!"
  kill -TERM "$build_pid" 2>/dev/null; kill_user_procs ) >/dev/null 2>&1 &
timer_pid=$!
wait "$build_pid"
build_ok=$?
cd /
kill "$timer_pid" 2>/dev/null || true
wait "$timer_pid" 2>/dev/null || true
if [ "$build_ok" -ne 0 ] && ! grep -qE "error:|undefined reference|fatal error" "$OUT/build.log"; then
    reason="firmware build failed (exit $build_ok, see build.log)"
    cp "$OUT/build.log" "$WORK/dump/build.log" 2>/dev/null || true
    kill_user_procs || true
    fail_build "$reason"
fi
kill_user_procs || true
if [ "$build_ok" -ne 0 ]; then
    echo "build of the flight computer failed:" >&2
    grep -E "error:|undefined reference|fatal error" "$OUT/build.log" | head -20 >&2 || tail -n 20 "$OUT/build.log" >&2
    reason="$(grep -m 1 -E "error:|undefined reference" "$OUT/build.log" || echo 'firmware build failed (see build.log)')"
    cp "$OUT/build.log" "$WORK/dump/build.log" 2>/dev/null || true
    fail_build "$reason"
fi

fc_elf="$USER_DIR/app/build/zephyr/zephyr.elf"
if [ ! -f "$fc_elf" ] || [ -L "$fc_elf" ] || [ ! -f "$fc_elf" ] || [ "$(head -c 4 "$fc_elf" | od -An -tx1 | tr -d ' \n')" != "7f454c46" ]; then
    echo "no regular ELF at $fc_elf after the unprivileged build" >&2
    fail_build "firmware build produced no regular ELF"
fi
cp "$fc_elf" "$WORK/fc.elf"

# --- Trusted phase: no 65534 process left; generate the script and run Renode as root. ---
python3 "$HARNESS/tools/gen_resc.py" --fc-elf "$WORK/fc.elf" \
    --bc-elf "$WORK/bc.elf" --out "$WORK/dump" --resc "$WORK/halo.resc" \
    --quantum 0.0001 --seconds "$VIRT_S"
python3 "$HARNESS/tools/run_renode.py" "$WORK/halo.resc" "$WORK/renode.log" --timeout "$RENODE_TIMEOUT_S" \
    --cpu-budget "$CPU_BUDGET_S" --memory-mib "$RENODE_MEMORY_MIB" \
    --dump "$WORK/dump" --output-mib "$RENODE_OUTPUT_MIB" --out "$WORK/run.json"
renode_status=$?
cp "$WORK/renode.log" "$OUT/renode.log" 2>/dev/null || true
cp "$WORK/dump/fc-console.log" "$OUT/fc_console.log" 2>/dev/null || true
cp "$WORK/dump/bc-evidence.log" "$OUT/bc_evidence.log" 2>/dev/null || true
if [ ! -s "$WORK/dump/bc-evidence.log" ]; then
    echo "no BC evidence log; renode exit $renode_status, last output:" >&2
    tail -n 20 "$WORK/renode.log" >&2
fi

python3 "$HARNESS/harness/lab_results.py" --dump "$WORK/dump" --output "$OUT" \
    --level "$LEVEL" --phase "$PHASE" --seed "$SEED" --build-log "$OUT/build.log" --run "$WORK/run.json" --fc-elf "$WORK/fc.elf"
status=$?
exit "$status"