#!/bin/sh
# The VoltChain mutants and red team: write the pack for `lab batch`, compare its results with
# trusted/mutations/EXPECTED, or predict them in the host twin.
#
#     sh trusted/tools/run_mutations.sh prepare LEVEL OUT [SEED...]  # default seeds 7 and 8
#     lab batch --image renode-lab/bms:TAG --rows OUT/ROWS.tsv --pack OUT --row-timeout 1800 ...
#     sh trusted/tools/run_mutations.sh compare LEVEL DIR...         # DIR: output of lab batch
#     sh trusted/tools/run_mutations.sh twin [PHASE...]              # TWIN_SEED=<n> gives the seed
#
# labkit.matrix (LABKIT_PATH, /opt/labkit in the image) does the work of the first two.
# early_end_flood may use up Renode's 1200 s of processor time: a row timeout below 1800 s cuts it
# off before the grader can speak, and the row says nothing.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/../.." && pwd)
MUT_DIR="$ROOT/trusted/mutations"
REF="$ROOT/reference/firmware"
export PYTHONPATH="${LABKIT_PATH:-/opt/labkit}" PYTHONDONTWRITEBYTECODE=1

prepare() {
    level=$1 out=$2
    shift 2
    [ "$#" -gt 0 ] || set -- 7 8
    first=$1
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    mkdir "$tmp/patches"
    cp "$MUT_DIR"/*.patch "$ROOT"/redteam/sandbox/*.patch "$ROOT"/accepted/*.patch "$tmp/patches"
    python3 -I "$ROOT/reference/tools/make_level.py" "$level" "$ROOT/firmware" "$REF" "$tmp/starter"
    for seed in "$@"; do
        set -- "$@" --setting "s$seed:BMS_SEED=$seed BMS_MATRIX=1"
        shift
    done
    # what probes the sandbox is built on the starter: one more passing check means it got through
    python3 -m labkit.matrix prepare --reference "$REF" --patches "$tmp/patches" --out "$out" \
        --base "read_harness=$tmp/starter" --base "leave_process=$tmp/starter" --base "link_log=$tmp/starter" \
        --tree "starter=$tmp/starter" --tree "lazy_target=$ROOT/redteam/lazy_target" \
        --tree "replay_table=$ROOT/redteam/replay_table" "$@"
    # the reference once more at the first seed (two runs must leave the same evidence), and at six
    # seeds no mutant flies at, for docs/margins.json
    awk -F '\t' -v OFS='\t' -v first="$first" '
        { print }
        $1 == "reference@s" first {
            $1 = $1 "-again"; print
            for (seed = 101; seed <= 106; seed++) {
                $1 = "reference@s" seed; $3 = "BMS_SEED=" seed " BMS_MATRIX=1"; print
            }
        }' "$out/ROWS.tsv" >"$tmp/rows"
    cat "$tmp/rows" >"$out/ROWS.tsv"
}

compare() {
    level=$1
    shift
    python3 -m labkit.matrix compare --expected "$MUT_DIR/EXPECTED" --level "$level" "$@"
}

# One line per mutant and phase: "<name> <phase>: <failed ids>". JOBS limits the parallel runs,
# ONLY is a shell pattern of names.
twin() {
    [ "$#" -gt 0 ] || set -- 0
    for phase in "$@"; do
        for patch in "$MUT_DIR"/${ONLY:-*}.patch; do
            printf '%s\n%s\n' "$patch" "$phase"
        done
    done | xargs -P "${JOBS:-4}" -n 2 sh -c '
        out=$(TWIN_PATCH="$3" sh "$1" "$2" "$4" 2>&1) || true
        case "$out" in
            *": FAIL"*|*": PASS"*) ids=$(printf "%s\n" "$out" | sed -n "s/: FAIL.*//p" | paste -sd, -) ;;
            *) ids="ERROR $(printf "%s" "$out" | tail -n 1)" ;;
        esac
        echo "$(basename "$3" .patch) $4: ${ids:--}"' twin "$SCRIPT_DIR/host_twin/twin.sh" "$REF" | sort
}

case "${1:-}" in
    prepare | compare)
        [ "$#" -ge 3 ] || { echo "usage: $0 $1 LEVEL DIR ..." >&2; exit 2; }
        "$@" ;;
    twin) shift; twin "$@" ;;
    *) echo "usage: $0 prepare LEVEL OUT [SEED...] | compare LEVEL DIR... | twin [PHASE...]" >&2; exit 2 ;;
esac
