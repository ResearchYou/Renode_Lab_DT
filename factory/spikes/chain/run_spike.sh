#!/usr/bin/env bash
# run_spike.sh OUT_DIR [PHASE...] - build the node once, run the phases one after another,
# then analyze. Runs inside one cluster job; never calls ./.lab itself.
#
# Phases: e1q100 e1q10 e2 e3 e4, each with an optional repeat count (e2:2 runs e2-1, e2-2).
# Default: e1q100:2 e2:2 e3 e1q10 e4:3. A run writes OUT_DIR/<run>/: the .resc, n<i>.log,
# renode.log, console.log and `meta` = "<virtual s> <quantum us> <wall s> <peak KiB> <rc>".
# The runs are sequential, so each wall second belongs to one Renode alone.
set -uo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
OUT=$(realpath -m "${1:-results}")
shift || true
PHASES="${*:-e1q100:2 e2:2 e3 e1q10 e4:3}"
ELF="$PWD/build/zephyr/zephyr.elf"
fails=0
mkdir -p "$OUT" || exit 1

echo "== build"
if ! west build -p always -b stm32f4_disco -d build node > "$OUT/build.log" 2>&1; then
    echo "BUILD FAILED"; tail -40 "$OUT/build.log"; exit 1
fi
echo "BUILD OK $(stat -c %s "$ELF") bytes"

run() { # run exp quantum_us seconds
    local name=$1 exp=$2 q=$3 secs=$4 dir="$OUT/$1" tmo t0 t1 rc wall peak
    tmo=$((120 + ${secs%.*} * 60 * 100 / q))
    [ "$tmo" -gt 1500 ] && tmo=1500
    python3 gen_resc.py --experiment "$exp" --quantum-us "$q" --seconds "$secs" \
        --elf "$ELF" --out-dir "$dir" || return 1
    echo "== $name: $(grep -c . "$dir/$exp.resc") lines, $(grep RunFor "$dir/$exp.resc" | tr '\n' ' ')timeout ${tmo}s"
    t0=$(date +%s.%N)
    (cd "$dir" && /usr/bin/time -v -o time.txt timeout "$tmo" \
        renode --disable-xwt --console "$dir/$exp.resc" > console.log 2>&1)
    rc=$?
    t1=$(date +%s.%N)
    wall=$(awk -v a="$t0" -v b="$t1" 'BEGIN { printf "%.1f", b - a }')
    peak=$(awk '/Maximum resident set size/ { print $NF }' "$dir/time.txt" 2>/dev/null)
    echo "$secs $q $wall ${peak:-0} $rc" > "$dir/meta"
    echo "   rc=$rc wall=${wall}s peak=${peak:-?}KiB $(for f in "$dir"/n*.log; do printf '%s:%s ' "$(basename "$f" .log)" "$(wc -l < "$f")"; done)"
    [ "$rc" -eq 0 ] || grep -m3 -i "error\|exception" "$dir/console.log"
    return "$rc"
}

for spec in $PHASES; do
    phase=${spec%%:*}
    reps=1
    [ "$spec" != "$phase" ] && reps=${spec##*:}
    case "$phase" in
        e1q100) exp=e1; q=100; secs=10 ;;
        e1q10) exp=e1; q=10; secs=10 ;;
        e2) exp=e2; q=100; secs=10 ;;
        e3) exp=e3; q=100; secs=8 ;;
        e4) exp=e4; q=100; secs=40 ;;
        *) echo "unknown phase $phase"; fails=$((fails + 1)); continue ;;
    esac
    for i in $(seq 1 "$reps"); do
        name=$phase
        [ "$reps" -gt 1 ] && name=$phase-$i
        run "$name" "$exp" "$q" "$secs" || fails=$((fails + 1))
    done
done

echo "== analyze"
python3 analyze.py --results "$OUT" --out "$OUT/summary.json" || fails=$((fails + 1))
echo "failing runs: $fails"
[ "$fails" -eq 0 ]
