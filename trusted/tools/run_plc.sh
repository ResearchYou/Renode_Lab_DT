#!/usr/bin/env bash
# The trusted half of a run: get the field node, then run the scenario under Renode.
#
#     trusted/tools/run_plc.sh node /tmp/plc            # before any participant code runs
#     trusted/tools/run_plc.sh run full 30 /tmp/plc     # with /tmp/plc/plc.elf in place
#
# Between the two, build_plc.py builds the participant's firmware and runs the frame-layer suite as
# another user. Nothing here reads or runs a participant's file except the ELF, which Renode loads.
# `node` wipes the work directory and makes it readable for root only.
#
# Exit status 3: the platform failed; <work>.platform_error then holds one line of text, and the run
# says nothing about the firmware. `run` leaves <work>/renode.json, which says how Renode ended.
set -euo pipefail

usage() {
    echo "usage: run_plc.sh node <work> | run <faults none|core|full> <seconds> <work>" >&2
    exit 2
}
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
WEST="${WEST_PYTHON:-west}"
# Processor seconds of Renode: three times the dearest accepted design (217 s, reference on aql27), up to the next
# 10 s. Renode keeps two cores busy, a crowded node gives it one: the wall clock limit stays above the budget even
# then. AQL_CPU_BUDGET_S (environment of the container) lowers it to see a run end early.
CPU_BUDGET_S="${AQL_CPU_BUDGET_S:-660}"
# The share of the virtual time so far that the PLC's processor may be busy, looked at every tenth of the run
# (gen_resc.py's marks): a firmware that never sleeps is stopped at the first look.
BUSY_LIMIT=0.6
WALL_LIMIT_S=1200

platform_error() {
    echo "platform error: $1" >&2
    printf '%s\n' "$1" >"$WORK.platform_error"
    exit 3
}

build_node() {
    rm -rf "$WORK" "$WORK.platform_error"
    mkdir -p "$(dirname "$WORK")"
    mkdir -m 0700 "$WORK"
    if [ -d "$TRUSTED/prebuilt" ]; then # in the image: built with it, checked against what it was built from
        PYTHONPATH="${LABKIT_DIR:-/opt/labkit}" python3 -P -m labkit.prebuilt take "$TRUSTED/prebuilt" field_node \
            --out "$WORK/field_node/build/zephyr/zephyr.elf" --source "$TRUSTED/field_node" --source "$TRUSTED/common" \
            --define BOARD=stm32f4_disco >"$WORK/field_node.build.log" 2>&1 && return 0
        cat "$WORK/field_node.build.log" >&2
        platform_error "the field node of the image is not the one its sources give"
    fi
    cp -r "$TRUSTED/field_node" "$WORK/field_node"
    cp -r "$TRUSTED/common" "$WORK/common"
    # Its own toolchain cache: the shared one of the SDK is writable for the participant's build.
    if ! "$WEST" build -p always -b stm32f4_disco -d "$WORK/field_node/build" "$WORK/field_node" \
        -- -DUSER_CACHE_DIR="$WORK/zcache" >"$WORK/field_node.build.log" 2>&1; then
        grep -E "error:|undefined reference" "$WORK/field_node.build.log" >&2 || tail -n 20 "$WORK/field_node.build.log" >&2
        platform_error "the trusted build of field_node failed"
    fi
}

run_renode() {
    case "$FAULTS" in none | core | full) ;; *) usage ;; esac
    case "${AQL_PHASE_MS:-0}" in
    '' | *[!0-9]*)
        echo "AQL_PHASE_MS must be a non-negative integer: $AQL_PHASE_MS" >&2
        exit 2
        ;;
    esac
    [ -f "$WORK/plc.elf" ] || platform_error "there is no PLC ELF to run"
    mkdir -p "$WORK/dump"
    # Renode does not wait for real time; the nodes' logs are the same byte for byte. AQL_ADVANCE_IMMEDIATELY=0
    # (environment of the container, never seen by the participant's code) makes it wait.
    local fast=()
    [ "${AQL_ADVANCE_IMMEDIATELY:-1}" != 0 ] && fast=(--advance-immediately)
    "$TOOLS/gen_resc.py" --plc "$WORK/plc.elf" \
        --node "$WORK/field_node/build/zephyr/zephyr.elf" --faults "$FAULTS" --seconds "$SECONDS_RUN" \
        --phase-ms "${AQL_PHASE_MS:-0}" --level0-mm "${AQL_LEVEL0_MM:-1500}" --storm-ms "${AQL_STORM_MS:-18100}" \
        --back-x100 "${AQL_BACK_X100:-400}" --back2-x100 "${AQL_BACK2_X100:-400}" \
        "${fast[@]}" --out-dir "$WORK/dump" || platform_error "the Renode script could not be written"

    # How Renode ended, whichever way, is for labkit.completion to judge (lab_results.py).
    PYTHONPATH="${LABKIT_DIR:-/opt/labkit}" python3 -m labkit.resc run "$WORK/dump/aqualine.resc" "$WORK/renode.out" \
        --plain --timeout "$WALL_LIMIT_S" --cpu-budget "$CPU_BUDGET_S" --busy-limit "$BUSY_LIMIT" --out "$WORK/renode.json" ||
        echo "renode ended with $?, last output:" "$(tail -n 5 "$WORK/renode.out" 2>/dev/null)" >&2
    [ -s "$WORK/renode.json" ] || platform_error "Renode could not be started"
    cat "$WORK/renode.json"
    echo "logs in $WORK/dump"
}

case "${1:-}" in
node)
    [ "$#" -eq 2 ] || usage
    WORK="$2"
    build_node
    ;;
run)
    [ "$#" -eq 4 ] || usage
    FAULTS="$2" SECONDS_RUN="$3" WORK="$4"
    run_renode
    ;;
*) usage ;;
esac
