#!/usr/bin/env bash
# Build the trusted nodes and a participant BMU firmware tree, run the 41 s scenario under
# Renode and keep the logs.
#
#     trusted/tools/run_bms.sh <bmu_dir> <work> [seconds]
#
# Order (factory/kit/SANDBOX.md in the hub):
#   1. the CMUs and the PDU come from the image, where labkit.prebuilt stored them and now checks that their
#      sources and the toolchain are the same (a difference is void); without a store they are built here;
#   2. labkit.sandbox records the trusted files: harness, scripts, labkit and the trusted ELFs by
#      content, the SDK, Zephyr and Renode by size, mode and change time;
#   3. the BMU is built through labkit.sandbox, as a user that can write one scratch directory and
#      cannot read the harness; everything of that user is killed before the ELF is fetched, and
#      links are refused;
#   4. the trusted files are compared; 5. the seed is drawn; 6. Renode runs as root.
# The work directory is wiped first and closed to others, so the firmware tree may be mounted
# read-only. Exit codes: 0 logs written, 1 the BMU did not build (bmu.build.failed), 2 trusted build
# failed, 3 the sandbox could not give its guarantees (void), 4 trusted files differ
# (trusted.changed), 5 Renode did not end by itself (renode.json; labkit.completion says whose fault).
set -euo pipefail

if [ "$#" -ne 2 ] && [ "$#" -ne 3 ]; then
    echo "usage: run_bms.sh <bmu_dir> <work> [seconds]" >&2
    exit 2
fi
BMU_DIR="$(cd "$1" && pwd)"
WORK="$2"
SECONDS_RUN="${3:-${VC_SECONDS:-41}}"
PHASE_US="${BMS_PHASE_US:-}"
# Both empty: a seed is drawn after the participant's build and gives the phase as well. A phase
# alone repeats a run of the fixed stimulus, seed 0.
SEED="${BMS_SEED:-${PHASE_US:+0}}"
case "$SEED" in
    *[!0-9]* | ???????????*) echo "BMS_SEED must be 0..4294967295: $SEED" >&2; exit 2 ;;
esac
if [ "${SEED:-0}" -gt 4294967295 ]; then
    echo "BMS_SEED must be 0..4294967295: $SEED" >&2
    exit 2
fi
case "$PHASE_US" in
    *[!0-9]*) echo "BMS_PHASE_US must be 0..99999: $PHASE_US" >&2; exit 2 ;;
esac
if [ "${PHASE_US:-0}" -gt 99999 ]; then
    echo "BMS_PHASE_US must be 0..99999: $PHASE_US" >&2
    exit 2
fi
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
WEST="${WEST_PYTHON:-west}"
export ZEPHYR_BASE="${ZEPHYR_BASE:-/opt/zephyrproject/zephyr}"
export ZEPHYR_TOOLCHAIN_VARIANT="${ZEPHYR_TOOLCHAIN_VARIANT:-zephyr}"
export ZEPHYR_SDK_INSTALL_DIR="${ZEPHYR_SDK_INSTALL_DIR:-/opt/zephyr-sdk}"
export PYTHONDONTWRITEBYTECODE=1 # a cache file root writes would look like a changed trusted file

sandbox() { # -P and /: no module comes from a directory of the participant
    (cd / && exec python3 -P -m labkit.sandbox "$@")
}

# --- Trusted build first: the CMUs and PDU are built as root before participant code runs. ---
rm -rf "$WORK"
mkdir -p "$WORK/dump"
chmod 0700 "$WORK" # copies of the trusted sources and ELFs: not for the participant's build

take_trusted() { # from the image, or void
    (cd / && exec python3 -P -m labkit.prebuilt take "$TRUSTED/prebuilt" "$1" --out "$WORK/$1.elf" \
        --source "$TRUSTED/$1" --source "$TRUSTED/common" --define BOARD=stm32f4_disco) || exit 3
}

build_trusted() {
    local app="$1"
    if [ -d "$TRUSTED/prebuilt" ]; then
        take_trusted "$app"
        return
    fi
    cp -r "$TRUSTED/$app" "$WORK/$app"
    [ -d "$WORK/common" ] || cp -r "$TRUSTED/common" "$WORK/common"
    if ! "$WEST" build -p always -b stm32f4_disco -d "$WORK/$app/build" "$WORK/$app" \
        -- -DUSER_CACHE_DIR="$WORK/zcache-$app" >"$WORK/$app.build.log" 2>&1; then
        echo "build of trusted $app failed:" >&2
        if ! grep -E "error:|undefined reference" "$WORK/$app.build.log" >&2; then
            tail -n 20 "$WORK/$app.build.log" >&2
        fi
        exit 2
    fi
    cp "$WORK/$app/build/zephyr/zephyr.elf" "$WORK/$app.elf"
}
build_trusted cmu
build_trusted pdu

# --- What the participant's code must not change, recorded before any of it runs. ---
SCRIPTS=/workspace/scripts
trusted_files=("$TRUSTED" /opt/labkit "$WORK/cmu.elf" "$WORK/pdu.elf")
protected=(--protect /opt/labkit)
if [ -d "$SCRIPTS" ]; then
    trusted_files+=("$SCRIPTS")
    protected+=(--protect "$SCRIPTS" --protect /workspace/output)
fi
quick=()
for tree in "$(dirname "$ZEPHYR_BASE")" "$ZEPHYR_SDK_INSTALL_DIR" /opt/renode; do
    if [ -d "$tree" ]; then
        quick+=(--quick "$tree")
    fi
done
sandbox snapshot "${quick[@]}" "$WORK/trusted.json" "${trusted_files[@]}" || exit 3

# --- Untrusted phase: the participant's build, as the sandbox's own user. ---
build_status=0
# shellcheck disable=SC2016 # $HOME is the sandbox user's
sandbox build --source "$BMU_DIR" --log "$WORK/bmu.build.log" --hide "$TRUSTED" --hide "$WORK" \
    "${protected[@]}" --fetch "build/zephyr/zephyr.elf=$WORK/bmu.elf" \
    -- bash -c '"$0" build -p always -b stm32f4_disco -d build app -- -DUSER_CACHE_DIR="$HOME/zcache"' "$WEST" \
    || build_status=$?
if [ "$build_status" -eq 1 ]; then
    echo "build of participant BMU failed:" >&2
    if ! grep -E "error:|undefined reference" "$WORK/bmu.build.log" >&2; then
        tail -n 20 "$WORK/bmu.build.log" >&2
    fi
    : > "$WORK/bmu.build.failed"
elif [ "$build_status" -ne 0 ]; then
    exit 3
fi

# --- Trusted phase: nothing of the participant's user is alive any more. ---
verify_status=0
sandbox verify "$WORK/trusted.json" >"$WORK/trusted.verify" || verify_status=$?
if [ "$verify_status" -eq 1 ]; then
    cp "$WORK/trusted.verify" "$WORK/trusted.changed"
    echo "trusted files differ after the build:" >&2
    head -n 20 "$WORK/trusted.changed" >&2
    exit 4
elif [ "$verify_status" -ne 0 ]; then
    exit 3
fi
if [ "$build_status" -ne 0 ]; then
    exit 1
fi

# The seed does not exist while the participant's code runs. It decides the start phase (one of 1000
# values in steps of the 100 us Renode quantum), the pack and the fault times (common/stimulus.py).
while [ -z "$SEED" ] || { [ "$SEED" -eq 0 ] && [ -z "${BMS_SEED:-}$PHASE_US" ]; }; do
    SEED="$(od -An -N4 -tu4 /dev/urandom | tr -d ' ')"
done
if [ -z "$PHASE_US" ]; then
    PHASE_US="$(python3 -P "$TRUSTED/common/stimulus.py" "$SEED" --phase)"
fi
echo "$PHASE_US" > "$WORK/phase"
echo "$SEED" > "$WORK/seed"
echo "BMS_SEED=$SEED BMS_PHASE_US=$PHASE_US (with BMS_MATRIX=1 they repeat this run)"

"$TOOLS/gen_resc.py" --cmu "$WORK/cmu.elf" \
    --pdu "$WORK/pdu.elf" --bmu "$WORK/bmu.elf" \
    --physics --seconds "$SECONDS_RUN" --out-dir "$WORK/dump" --phase-us "$PHASE_US" --seed "$SEED"

# The processor budget is three times the dearest accepted design (285.909 s at level 3 of bms17mx,
# f5_next_slot at seed 7; the reference used 250 s at most), up to the next 10 s. The wall clock limit is above it, so firmware
# that makes the simulation slow meets the budget first.
CPU_BUDGET_S=860
WALL_LIMIT_S=1500
# A firmware that never sleeps is stopped at the first pace mark whose share is above this (labkit.resc).
BUSY_LIMIT=0.6
renode_status=0
(cd / && exec python3 -P -m labkit.resc run "$WORK/dump/voltchain.resc" "$WORK/renode.out" --plain \
    --timeout "$WALL_LIMIT_S" --cpu-budget "$CPU_BUDGET_S" --busy-limit "$BUSY_LIMIT" --out "$WORK/renode.json") || renode_status=$?
wc -c <"$WORK/renode.out" | sed 's/^/renode output bytes: /'
if [ "$renode_status" -ne 0 ]; then
    echo "renode exited with $renode_status, last output:" >&2
    tail -n 20 "$WORK/renode.out" >&2
    exit 5
fi
cp "$WORK/dump/n0.log" "$WORK/output-bmu.log" 2>/dev/null || true
echo "logs in $WORK/dump"
