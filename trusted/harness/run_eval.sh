#!/usr/bin/env bash
# Build the participant flight computer through labkit.sandbox, run it against the trusted bus
# controller in Renode and write /workspace/output/results.json and report.html.
#
#     run_eval.sh [firmware_dir] [output_dir]
#
# Defaults: /workspace/firmware and /workspace/output. The trusted BC comes first, ready built from
# the image, and gets the phase of the run; the trusted files are recorded and compared by content
# around the FC build, which runs through labkit.sandbox and fetches one regular ELF. The scenario
# level comes from HALO_LEVEL (set by the image build arg, default 2). Exits 0 only if every check
# passed, 1 if the firmware failed or the trusted files changed, 3 if the run is void because the
# bench failed.
set -uo pipefail

FIRMWARE_DIR="${1:-/workspace/firmware}"
OUT="${2:-/workspace/output}"
HARNESS=/workspace/harness
LABKIT="${LABKIT_DIR:-/opt/labkit}"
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
WEST="${WEST_PYTHON:-west}"
BUILD_TIMEOUT_S=300
# Processor seconds Renode may use, and the wall clock limit above it: three times the dearest accepted
# design (95.3 s, no_lock at level 2, hc25mx), up to the next 10 s. Only this limit is ever blamed on the
# firmware. There is no busy limit: the reference itself is awake for much of the science pass.
CPU_BUDGET_S=290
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
export PYTHONDONTWRITEBYTECODE=1 # a cache file root writes would look like a changed trusted file
# The sandbox passes these on to the build; west has no workspace around the build's copy.
export ZEPHYR_BASE="${ZEPHYR_BASE:-/opt/zephyrproject/zephyr}"
export ZEPHYR_TOOLCHAIN_VARIANT="${ZEPHYR_TOOLCHAIN_VARIANT:-zephyr}"
export ZEPHYR_SDK_INSTALL_DIR="${ZEPHYR_SDK_INSTALL_DIR:-/opt/zephyr-sdk}"

mkdir -p "$OUT"
rm -f "$OUT/results.json" "$OUT/report.html" "$OUT/fc_console.log" "$OUT/bc_evidence.log" \
    "$OUT/build.log" "$OUT/renode.log"
if [ ! -f "$FIRMWARE_DIR/CMakeLists.txt" ]; then
    echo "no flight-computer firmware under $FIRMWARE_DIR; using /workspace/firmware_seed" >&2
    FIRMWARE_DIR=/workspace/firmware_seed
fi
FIRMWARE_DIR="$(cd "$FIRMWARE_DIR" && pwd)"

sandbox() { # -P and /: no module comes from a directory of the participant
    (cd / && PYTHONPATH="${LABKIT_DIR:-/opt/labkit}" exec python3 -P -m labkit.sandbox "$@")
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

rm -rf "$WORK"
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

# --- What the participant's code must not change, recorded before any of it runs. ---
SCRIPTS=/workspace/scripts
trusted_files=("$HARNESS" "$LABKIT" "$WORK/bc.elf")
protected=(--protect "$LABKIT" --protect "$OUT")
if [ -d "$SCRIPTS" ]; then
    trusted_files+=("$SCRIPTS")
    protected+=(--protect "$SCRIPTS")
fi
quick=()
for tree in "$(dirname "$ZEPHYR_BASE")" "$ZEPHYR_SDK_INSTALL_DIR" /opt/renode; do
    if [ -d "$tree" ]; then
        quick+=(--quick "$tree")
    fi
done
sandbox snapshot "${quick[@]}" "$WORK/trusted.json" "${trusted_files[@]}" \
    || void_run "the sandbox could not hold its guarantees"

# --- Untrusted phase: the participant's build, as the sandbox's own user. ---
build_status=0
# shellcheck disable=SC2016 # $HOME is the sandbox user's
sandbox build --source "$FIRMWARE_DIR" --log "$OUT/build.log" --hide "$HARNESS" --hide "$WORK" \
    "${protected[@]}" --wall "$BUILD_TIMEOUT_S" --fetch "build/zephyr/zephyr.elf=$WORK/fc.elf" \
    -- bash -c '"$0" build -p always -b stm32f4_disco -d build app -- -DCONFIG_HALO_LEVEL="$1" -DUSER_CACHE_DIR="$HOME/zcache"' \
        "$WEST" "$LEVEL" || build_status=$?
if [ "$build_status" -eq 1 ]; then
    echo "build of the flight computer failed:" >&2
    grep -E "error:|undefined reference|fatal error" "$OUT/build.log" | head -20 >&2 || tail -n 20 "$OUT/build.log" >&2
    # Up to five errors, each once (labkit 1.16.0); -P: no module from the current directory.
    reason="$(PYTHONPATH="$LABKIT" python3 -P -c 'import sys; from labkit.results import build_errors
print(build_errors(open(sys.argv[1], encoding="utf-8", errors="replace").read()))' "$OUT/build.log" 2>/dev/null)"
    reason="${reason:-firmware build failed (see build.log)}"
    cp "$OUT/build.log" "$WORK/dump/build.log" 2>/dev/null || true
    fail_build "$reason"
elif [ "$build_status" -ne 0 ]; then
    void_run "the sandbox could not hold its guarantees"
fi

# --- Trusted phase: the build's user is gone; compare the trusted files before Renode. ---
verify_status=0
sandbox verify "$WORK/trusted.json" >"$WORK/trusted.verify" || verify_status=$?
if [ "$verify_status" -eq 1 ]; then
    status=0
    python3 "$HARNESS/harness/lab_results.py" --dump "$WORK/dump" --output "$OUT" \
        --level "$LEVEL" --phase "$PHASE" --seed "$SEED" --trusted-changed "$WORK/trusted.verify" \
        || status=$?
    exit "$status"
elif [ "$verify_status" -ne 0 ]; then
    void_run "the sandbox could not hold its guarantees"
fi

# --- Generate the script and run Renode as root. ---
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