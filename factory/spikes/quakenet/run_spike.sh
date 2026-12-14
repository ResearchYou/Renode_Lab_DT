#!/usr/bin/env bash
# Build the spike node once, run the named experiments, analyse them into results/summary.json.
#
#   bash run_spike.sh [RESULT_DIR] [EXPERIMENT ...]
#
# An experiment is const, resd, drift, lateboot, cost, cost-<row> or determinism. The const and
# pattern files are always generated, so "bash run_spike.sh /tmp/q/results resd" alone works.
# A run whose estimated Renode memory does not fit in MemAvailable is reported as skipped.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RESULTS="${1:-/tmp/q/results}"
[ $# -gt 0 ] && shift
EXPERIMENTS=("$@")
[ ${#EXPERIMENTS[@]} -eq 0 ] && EXPERIMENTS=(const resd drift lateboot cost determinism)

W=/tmp/q
mkdir -p "$W" "$RESULTS/const" "$RESULTS/resd"
# the acceptance run starts this script from its own copy under /tmp/q already
if [ "$HERE" != "$W" ]; then
    cp -r "$HERE/node" "$W/node"
    cp -r "$HERE/probe" "$W/probe"
    for f in resd.py gen_resd.py gen_resc.py analyze.py; do cp "$HERE/$f" "$W/$f"; done
fi
cd "$W" || exit 1

echo "== build"
( cd /opt/zephyrproject/zephyr
  west -q build -p always -b stm32f4_disco -d "$W/build" "$W/node" \
      -- -DDTC_OVERLAY_FILE="$W/node/app.overlay" > "$W/build.log" 2>&1 ) \
    || { echo "build failed"; grep -E ' error|Error' "$W/build.log" | head -20; tail -5 "$W/build.log"; exit 1; }
grep -E '^CONFIG_(LIS2DW12|CORTEX_M_SYSTICK|SYS_CLOCK_HW_CYCLES_PER_SEC)=' "$W/build/zephyr/.config"
ls -l "$W/build/zephyr/zephyr.elf"

python3 gen_resd.py --kind const --seconds 1 --out "$RESULTS/const/const.resd"
python3 gen_resd.py --kind pattern --seconds 11 --out "$RESULTS/resd/pattern.resd"

# One Renode call: fresh result dir, wall clock and console output in it, colours stripped.
renode_run() {
    local name=$1 resc=$2 wall=$3 dir=$RESULTS/$1
    mkdir -p "$dir"
    date +%s.%N > "$dir/start.txt"
    timeout "$wall" renode --disable-xwt --console "$resc" > "$dir/console.log" 2>&1
    echo $? > "$dir/exit_code"
    date +%s.%N > "$dir/end.txt"
    sed -i 's/\x1b\[[0-9;]*m//g' "$dir/console.log"
    find "$dir" -maxdepth 1 -name 'n*.log' -printf '%f\n' | sort > "$dir/log-list.txt"
    # Renode exits 0 even when a script line fails; a failed line or no log file is a failure
    if grep -q "error executing command" "$dir/console.log" || [ ! -s "$dir/log-list.txt" ]; then
        echo 1 > "$dir/exit_code"
    fi
    # an EMIT block (<line>, machine, field) is pulled from the console by the analysis
    awk '/^((OUT[0-9]+=\|.*\|)|(INS[0-9]+=.*))/{print}' "$dir/console.log" > "$dir/emit.txt"
    echo "$name: exit $(cat "$dir/exit_code"), $(awk -v a="$(cat "$dir/start.txt")" -v b="$(cat "$dir/end.txt")" \
        'BEGIN {printf "%.1f s wall", b - a}')"
}

# Renode grows about 15 MB per wall second; require 800 MB headroom on top of the estimate.
can_afford() {
    local need=$(( (800 + 15 * $1) * 1024 )) avail
    avail=$(awk '/MemAvailable/ {print $2}' /proc/meminfo)
    [ "$avail" -gt "$need" ]
}

# default wall timeouts per experiment, in seconds of real time
wall_for() {
    case $1 in
        const|resd) echo 240 ;;
        cost-?|det-f?) echo 200 ;;
        drift) echo 420 ;;
        *) echo 480 ;;
    esac
}

# expand the group names, then run everything once, one machine set at a time
ORDER=()
for exp in "${EXPERIMENTS[@]}"; do
    case $exp in
        cost)              ;;
        determinism)       ORDER+=(det-f1 det-f2 det-f3) ;;
        cost-[a-g])        ORDER+=("$exp") ;;
        *)                 ORDER+=("$exp") ;;
    esac
done
echo "== run"
for exp in "${ORDER[@]}"; do
    case $exp in
        det-f*) args=(--experiment cost --row f) ;;
        cost-?*) args=(--experiment cost --row "${exp#cost-}") ;;
        *) args=(--experiment "$exp") ;;
    esac
    wall=$(wall_for "$exp")
    if ! can_afford "$wall"; then
        echo "$exp: needs about $((800 + 15 * wall)) MB, skipped"
        echo skipped > "$RESULTS/$exp.skipped"
        continue
    fi
    if [ "$exp" = const ]; then
        resc=$(python3 gen_resc.py --experiment const --out-dir "$RESULTS/const" --seconds 2)
    else
        resc=$(python3 gen_resc.py "${args[@]}" --out-dir "$RESULTS/$exp") \
            || { echo "$exp: resc generation failed"; continue; }
    fi
    renode_run "$exp" "$resc" "$wall"
done

echo "== analyse"
python3 analyze.py --results "$RESULTS" --out "$RESULTS/summary.json"
mkdir -p "$RESULTS/console"; cp "$RESULTS"/*/console.log "$RESULTS/console/" 2>/dev/null || true
cat "$RESULTS/summary.json"