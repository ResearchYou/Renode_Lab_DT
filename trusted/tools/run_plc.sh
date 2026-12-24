#!/usr/bin/env bash
# The trusted half of a run: build the field node, then run the scenario under Renode.
#
#     trusted/tools/run_plc.sh node /tmp/plc            # before any participant code runs
#     trusted/tools/run_plc.sh run full 30 /tmp/plc     # with /tmp/plc/plc.elf in place
#
# Between the two, build_plc.py builds the participant's firmware and runs the frame-layer suite as
# another user. Nothing here reads or runs a participant's file except the ELF, which Renode loads.
# `node` wipes the work directory and makes it readable for root only.
#
# Exit status 3: the platform failed; <work>.platform_error then holds one line of text, and the run
# says nothing about the firmware.
set -euo pipefail

usage() {
    echo "usage: run_plc.sh node <work> | run <faults none|core|full> <seconds> <work>" >&2
    exit 2
}
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TRUSTED="$(dirname "$TOOLS")"
WEST="${WEST_PYTHON:-west}"

platform_error() {
    echo "platform error: $1" >&2
    printf '%s\n' "$1" >"$WORK.platform_error"
    exit 3
}

build_node() {
    rm -rf "$WORK" "$WORK.platform_error"
    mkdir -p "$(dirname "$WORK")"
    mkdir -m 0700 "$WORK"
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
    # AQL_ADVANCE_IMMEDIATELY=1 (environment of the container, never seen by the participant's code):
    # Renode does not wait for real time. Off until a run shows the same logs with it.
    local fast=()
    [ "${AQL_ADVANCE_IMMEDIATELY:-0}" = 1 ] && fast=(--advance-immediately)
    "$TOOLS/gen_resc.py" --plc "$WORK/plc.elf" \
        --node "$WORK/field_node/build/zephyr/zephyr.elf" --faults "$FAULTS" --seconds "$SECONDS_RUN" \
        --phase-ms "${AQL_PHASE_MS:-0}" --level0-mm "${AQL_LEVEL0_MM:-1500}" --storm-ms "${AQL_STORM_MS:-18100}" \
        "${fast[@]}" --out-dir "$WORK/dump" || platform_error "the Renode script could not be written"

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
