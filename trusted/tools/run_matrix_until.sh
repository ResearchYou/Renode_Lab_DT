#!/usr/bin/env bash
# Run matrix rows in the given order (mutant pairs def then c55), stopping cleanly before
# MATRIX_CUTOFF_EPOCH so the container still finishes and collects its outputs.
set -u
OUT="${1:?usage: run_matrix_until.sh OUTDIR MUTANT...}"
shift
CUT="${MATRIX_CUTOFF_EPOCH:-0}"
mkdir -p "$OUT"
cd "$(dirname "${BASH_SOURCE[0]}")/.."
for name in "$@"; do
    for setting in def c55; do
        if [ "$CUT" -gt 0 ] && [ "$(date +%s)" -ge "$CUT" ]; then
            echo "=== DEADLINE skip $name $setting $(date +%H:%M:%S)"
            continue
        fi
        if [ "$setting" = def ]; then
            cut=(SP_CUT_A_PCT=40 SP_CUT_B_MS=0 SP_CUT_C_MS=2)
        else
            cut=(SP_CUT_A_PCT=55 SP_CUT_B_MS=450 SP_CUT_C_MS=15)
        fi
        work="/tmp/sp-matrix-$name-$setting"
        mut="/tmp/spm-$name-$setting"
        log="$OUT/$name-$setting.log"
        echo "=== start $name $setting $(date +%H:%M:%S)"
        env "${cut[@]}" SP_WORK="$work" SP_MUT_WORK="$mut" \
            bash tools/run_mutant.sh "$name" > "$log" 2>&1
        rc=$?
        if [ -f "$work/run/check.txt" ]; then
            cp "$work/run/check.txt" "$OUT/$name-$setting.check.txt"
        fi
        echo "=== done $name $setting rc=$rc $(date +%H:%M:%S)"
        grep -E "winter:|^FAIL " "$log" | head -20
        rm -rf "$work" "$mut"
    done
done
