#!/bin/sh
# Run a BMU firmware tree in the host twin and judge the logs with check_bms.py.
#
#     trusted/tools/host_twin/twin.sh <firmware_dir> [phase_us] [out_dir]
#
# TWIN_SEED=<n> gives the stimulus and the start phase of that seed (0, the fixed one, when unset); a
# phase argument overrides the phase only. TWIN_PATCH=<file> applies a patch to a copy of the tree first. The tree is compiled with
# -D__arm__ (TWIN_DEFINES overrides it), so code meant only for the target is what runs. A
# prediction for the RUNS WANTED list, never a grade: twin.c says what is not modelled.
set -eu

HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
TRUSTED=$(CDPATH= cd -- "$HERE/../.." && pwd)
FW=$(CDPATH= cd -- "${1:?usage: twin.sh <firmware_dir> [phase_us] [out_dir]}" && pwd)
SEED=${TWIN_SEED:-0}
PHASE=${2:-$(python3 "$TRUSTED/common/stimulus.py" "$SEED" --phase)}
TWIN_STIM=$(python3 "$TRUSTED/common/stimulus.py" "$SEED" --words)
export TWIN_STIM
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
OUT=${3:-$WORK/logs}
mkdir -p "$OUT" "$WORK/obj"
cp -r "$FW" "$WORK/fw"
if [ -n "${TWIN_PATCH:-}" ]; then
    (cd "$WORK/fw" && patch -s -p1) <"$TWIN_PATCH"
fi
CC=${CC:-cc}
FLAGS="-std=gnu11 -O1 -ffp-contract=off"
for f in "$WORK"/fw/src/*.c; do
    # shellcheck disable=SC2086
    $CC $FLAGS ${TWIN_DEFINES:--D__arm__=1} ${TWIN_CPPFLAGS:-} -Dmain=bmu_main -I"$HERE/include" \
        -I"$WORK/fw/include" -I"$WORK/fw/src" -c "$f" -o "$WORK/obj/bmu_$(basename "$f" .c).o"
done
# The trusted side has functions of the same name as the participant's: rename the trusted ones.
for f in "$HERE/twin.c" "$TRUSTED/common/chain_frame.c" "$TRUSTED/common/pack_model.c" "$TRUSTED/common/stimulus.c"; do
    # shellcheck disable=SC2086
    $CC $FLAGS -Wall -Wextra ${TWIN_CPPFLAGS:-} -Dchain_rec_decode=trusted_rec_decode -Dchain_rec_encode=trusted_rec_encode \
        -Dchain_frame_parse=trusted_frame_parse -Dchain_frame_build=trusted_frame_build \
        -Dchain_crc16=trusted_crc16 -Dpdu=trusted_pdu -I"$HERE/include" -I"$TRUSTED/common" \
        -c "$f" -o "$WORK/obj/trusted_$(basename "$f" .c).o"
done
$CC -o "$WORK/twin" "$WORK"/obj/*.o
timeout 60 "$WORK/twin" "$OUT" "$PHASE"
python3 "$TRUSTED/tools/check_bms.py" "$OUT"
