#!/usr/bin/env bash
# Run the HALO-7 scenario against the participant firmware in /workspace/firmware.
#
#     /workspace/scripts/entrypoint.sh
#
# The scenario level is baked into the image (docker build --build-arg HALO_LEVEL=1|2, default
# 2) and can be overridden with HALO_LEVEL. The harness (trusted/ minus reference/, root-owned)
# lives in /workspace/harness: run_eval.sh builds the flight computer as uid 65534 in a copy,
# takes the trusted bus controller the image holds ready built, runs both in Renode for 10.1 virtual s and calls
# lab_results.py, which writes /workspace/output/results.json (labkit format) and report.html.
# Exits 0 only when every check passed, 3 when the bench failed (a void run). A build failure
# still writes the report with the compiler log.
set -uo pipefail

# The trusted phase knob: HALO_PHASE_US (0..9999) shifts every uplink command relative to the
# SYNC grid. A value set by hand overrides the draw; otherwise it is drawn from the run seed
# HALO_SEED (also drawn when unset) and printed first so the run can be replayed with either.
if [ -n "${HALO_PHASE_US:-}" ]; then
    PHASE_US="$HALO_PHASE_US"
    PHASE_SOURCE="HALO_PHASE_US"
    SEED="${HALO_SEED:-0}"
else
    if [ -n "${HALO_SEED:-}" ]; then
        SEED="$HALO_SEED"
        PHASE_SOURCE="HALO_SEED"
    else
        SEED=$(( ( $(od -An -N4 -tu4 /dev/urandom) % 2147483647 ) + 1 ))
        PHASE_SOURCE="drawn"
    fi
    case "$SEED" in
        ''|*[!0-9]*) echo "HALO_SEED must be a non-negative integer: $SEED" >&2; exit 2 ;;
    esac
    PHASE_US=$(( SEED % 10000 ))
fi
case "$SEED" in
    ''|*[!0-9]*) echo "HALO_SEED must be a non-negative integer: $SEED" >&2; exit 2 ;;
esac
case "$PHASE_US" in
    ''|*[!0-9]*) echo "HALO_PHASE_US must be 0..9999: $PHASE_US" >&2; exit 2 ;;
esac
if [ "$PHASE_US" -gt 9999 ]; then
    echo "HALO_PHASE_US must be 0..9999: $PHASE_US" >&2
    exit 2
fi
export HALO_SEED="$SEED" HALO_PHASE_US="$PHASE_US"
echo "HALO_SEED=$SEED HALO_PHASE_US=$PHASE_US (phase from $PHASE_SOURCE; replay with HALO_SEED=$SEED or HALO_PHASE_US=$PHASE_US)"

export HALO_LEVEL="${HALO_LEVEL:-2}"
exec bash /workspace/harness/harness/run_eval.sh /workspace/firmware /workspace/output