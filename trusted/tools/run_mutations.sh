#!/usr/bin/env bash
# Run the hc-02c mutation matrix on the cluster (inside a lab job): every entry of
# trusted/mutations/EXPECTED (or the names given on the command line) is built at level 2
# with trusted/run_bc.sh and its FAIL check ids are compared with the expectation.
#
#   run_mutations.sh [NAMES...]
#
# trusted/tools/mutant_tree.py makes the firmware tree of each row: `starter` and `reference` as
# they are, every other row as a patch on a copy of the reference, or of the starter when the
# patch says `# base: starter`. Two builds/runs go at a time, each in its own scratch directory.
#
# Prints one line per entry,
#   MUTATION <name>: expected FAIL <ids> got FAIL <ids> MATCH|MISMATCH
# then `MUTATIONS <k>/<n> MATCH`. Exit 1 on any MISMATCH, 2 on a bad name or a patch that
# does not apply.
set -euo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"     # trusted/
REPO="$(cd "$HERE/.." && pwd)"
WORK="${MUT_WORK:-/tmp/halo-mut}"
PAR="${MUT_PAR:-2}"
# raw_science streams raw frames, so its Renode run can exceed the 300 s wall cap once the
# reference also pays the calibration/CRC work; allow mutation runs 600 s.
export RENODE_TIMEOUT_S="${RENODE_TIMEOUT_S:-600}"

if [ "$#" -gt 0 ]; then
    selected=("$@")
else
    mapfile -t selected < <(python3 "$HERE/tools/matrix_rows.py" names)
fi

rm -rf "$WORK"
mkdir -p "$WORK"

# All rows of one matrix run use the same BC plan (same level and HALO_PHASE_US). Build it
# once and share the build directory; FC builds still run per row.
BC_SHARED=""
if [ -z "${MUT_NO_SHARE_BC:-}" ]; then
    BC_SHARED="$WORK/b-bc-shared"
    (cd "$HERE" && west build -p always -b stm32f4_disco -d "$BC_SHARED" bc -- \
        -DHALO_SCI_N="${SCI_N:-512}" -DCONFIG_HALO_LEVEL=2 -DHALO_PHASE_US="${HALO_PHASE_US:-0}" \
        > "$WORK/build-bc-shared.log" 2>&1) || {
        tail -30 "$WORK/build-bc-shared.log"
        exit 1
    }
fi
export BC_SHARED
FC_SHARED_BUILD=""
FC_SRC_SHARED=""
if [ -z "${MUT_NO_SHARE_FC:-}" ]; then
    FC_SHARED_BUILD="$WORK/b-fc-shared"
    FC_SRC_SHARED="$WORK/fc-src"
fi
export FC_SHARED_BUILD FC_SRC_SHARED

run_one() { # name
    local name="$1" dir="$WORK/fc-$name" log="$WORK/log-$name.txt" rc=0
    if ! python3 "$HERE/tools/mutant_tree.py" "$name" "$dir" --repo "$REPO"; then
        return 2
    fi
    LEVEL=2 FC_DIR="$dir" BC_DIR="$BC_SHARED" WORK="$WORK/work-$name" bash "$HERE/run_bc.sh" > "$log" 2>&1 || true
    python3 "$HERE/tools/matrix_rows.py" verdict "$name" "$log" > "$WORK/result-$name.txt" || rc=$?
    [ "$rc" -ne 2 ] # 1 is a MISMATCH, counted below
}

rc=0
pids=()
for name in "${selected[@]}"; do
    run_one "$name" &
    pids+=($!)
    if [ "${#pids[@]}" -ge "$PAR" ]; then
        for pid in "${pids[@]}"; do
            wait "$pid" || rc=$?
        done
        pids=()
    fi
done
for pid in "${pids[@]}"; do
    wait "$pid" || rc=$?
done
if [ "$rc" -ne 0 ]; then
    exit "$rc"
fi

match=0
for name in "${selected[@]}"; do
    line="$(cat "$WORK/result-$name.txt")"
    echo "$line"
    case "$line" in
        *" MATCH") match=$((match + 1)) ;;
    esac
done
echo "MUTATIONS $match/${#selected[@]} MATCH"
[ "$match" -eq "${#selected[@]}" ]
