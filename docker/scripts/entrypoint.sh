#!/usr/bin/env bash
# Run the VanGate scenario against the participant firmware in /workspace/firmware.
#
#     bash -lc "exec /workspace/scripts/entrypoint.sh"
#
# The level is baked into the image (docker build --build-arg VG_LEVEL=1|2, default 2).
# Seed and phase are drawn per run unless VG_SEED / GW_PHASE_US are set by hand (replay).
# Prints the seed/phase line first, then builds and runs the trusted shift in Renode and
# writes /workspace/output/results.json and report.html. Exits 0 only when every check passed.
set -uo pipefail

OUT=/workspace/output
LEVEL="${VG_LEVEL:-2}"
mkdir -p "$OUT"

if [ -n "${VG_SEED:-}" ]; then
    SEED="$VG_SEED"
else
    SEED="$(python3 -c 'import secrets; print(secrets.randbelow(0xFFFFFFFF) + 1)')"
fi
if [ -n "${GW_PHASE_US:-}" ]; then
    PHASE="$GW_PHASE_US"
else
    PHASE="$(python3 -c 'import secrets; print(secrets.randbelow(50000))')"
fi

SEED_LINE="VG04 level=$LEVEL seed=$SEED phase_us=$PHASE replay: VG_SEED=$SEED GW_PHASE_US=$PHASE bash /workspace/scripts/entrypoint.sh"
echo "$SEED_LINE"
exec bash /workspace/harness/harness/run_eval.sh /workspace/firmware "$OUT" \
    "$SEED" "$PHASE" "$LEVEL" "$SEED_LINE"
