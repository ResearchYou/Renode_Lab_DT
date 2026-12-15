#!/usr/bin/env bash
# Build the spike node once, run the named experiments, analyse them into results/summary.json.
#
#   bash run_spike.sh [RESULT_DIR] [EXPERIMENT ...]
#
# An experiment is const, resd, drift, lateboot, cost, cost-<row>, determinism, path-<row> or
# table (all path rows, one output dir each). The const and pattern files are always generated,
# so "bash run_spike.sh /tmp/q/results resd" alone works.
# A path row is one sensor question of qn-sp4 (inside the container, so the lab log has the
# numbers): q1 and q1-idle baseline, q2 LIS2DW12 FIFO, q3 QnAccel, q4-4 and q4-7 the scale.
# A bare row name (q1, q3, ...) runs that row two times in one dir and appends the values,
# instruction counts and identical check to results/table.txt.
# The whole lab output is wanted: the node's own lines stay on stderr and the tests are not
# touched.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

RESULTS="${1:-lab-runs/qn-sp4}"
W=/tmp/q
# the experiment names are the ones after the result dir (run_spike.sh DIR ROW...)
EXPERIMENTS=("${@:2}")
ROWS=("${@:2}")
[ ${#EXPERIMENTS[@]} -eq 0 ] && EXPERIMENTS=(const resd drift lateboot cost determinism)
mkdir -p "$W" "$RESULTS/const" "$RESULTS/resd"
RESULTS="$(cd "$RESULTS" && pwd)"
# the acceptance run starts this script from its own copy under /tmp/q already
if [ "$HERE" != "$W" ]; then
    cp -r "$HERE/node" "$W/node"
    cp -r "$HERE/probe" "$W/probe"
    cp "$HERE/QnAccel.cs" "$W/QnAccel.cs"
    for f in resd.py gen_resd.py gen_resc.py analyze.py k.awk check_burst.py; do
        [ -f "$HERE/$f" ] && cp "$HERE/$f" "$W/$f"
    done
fi
cd "$W" || exit 1

echo "== build"
( cd /opt/zephyrproject/zephyr
  west -q build -p always -b stm32f4_disco -d "$W/build" "$W/node" \
      -- -DDTC_OVERLAY_FILE="$W/node/app.overlay" > "$W/build.log" 2>&1 ) \
    || { echo "build failed"; grep -E ' error|Error' "$W/build.log" | head -20; tail -5 "$W/build.log"; exit 1; }
grep -E '^CONFIG_(LIS2DW12|CORTEX_M_SYSTICK|SYS_CLOCK_HW_CYCLES_PER_SEC)=' "$W/build/zephyr/.config"
ls -l "$W/build/zephyr/zephyr.elf"

# One Renode call: fresh result dir, wall clock and console output in it, colours stripped.
renode_run() {
    local resc=${resc:-$PWD/$1.resc}
    # the run name comes first; it also tells the out dir (q1-r1-5 runs in path-q1, so both
    # runs of a row share it)
    local out=$1 wall=$2 dir log row=${1%%-r[0-9]*} run
    # Each run gets its own directory (path-<row>/run<N>): Renode names the machine logs
    # n0.log, n1.log, ... and the console console.log, so two runs of a row cannot collide
    run=${out##*-r}; run=${run%%-*}
    dir="$RESULTS/path-${row#path-}/run$run"
    mkdir -p "$dir" "$RESULTS/wall-${row#path-}"
    date +%s.%N > "$dir/start.txt"
    timeout "$wall" renode --disable-xwt --console "$resc" > "$dir/console.log" 2>&1
    # Renode exits non-zero after every clean quit, so only the checks below fail a run
    echo 0 > "$dir/exit_code"
    date +%s.%N > "$dir/end.txt"
    # the wall time is kept on its own, whole seconds; the shell has no floating point
    awk '{printf "%.0f", $1}' "$dir/end.txt" > "$dir/wall.txt"
    awk '{printf " %.0f\n", $1}' "$dir/start.txt" >> "$dir/wall.txt"
    sed -i 's/\x1b\[[0-9;]*m//g' "$dir/console.log"
    # Renode may still be renaming and opening the machine log when the console thread is gone;
    # its imports are written before the machines start, so this usually just falls through
    for k in $(seq 1 30); do
        grep -q 'Machine started\|Loaded monitor' "$dir/console.log" && break
        sleep 0.1
    done
    find "$dir" -maxdepth 1 -name 'n*.log' -printf '%f\n' | sort -V > "$dir/log-list.txt"
    if grep -q "error executing command" "$dir/console.log" || [ ! -s "$dir/log-list.txt" ]; then
        echo 1 > "$dir/exit_code"
    fi
    # an EMIT block (<line>, machine, field) is pulled from the console by the analysis
    awk '/^((OUT[0-9]+=\|.*\|)|^INS[0-9]+=)/{print}' "$dir/console.log" > "$dir/$out.emit.txt"
    echo "$out: exit $(cat "$dir/exit_code"), $(( $(cut -d' ' -f1 "$dir/wall.txt") - $(cut -d' ' -f2 "$dir/wall.txt") )) s wall" | tee -a "$RESULTS/all.txt"
    { echo "  con($dir): $(wc -l < "$dir/console.log") lines, tail:"; tail -12 "$dir/console.log" | sed 's/^/  con: /'; } >&2
    grep -n -m 5 'Exception\|Traceback\|error' "$dir/console.log" >> "$RESULTS/all.txt" 2>/dev/null
    cp "$dir/wall.txt" "$RESULTS/wall-${row#path-}/$out.wall"
    # a builtin echo with the descriptors flushed: the redirect of the whole script must not
    # hold the node lines back until the end
    echo "  con: $(wc -l < "$dir/console.log") console lines, tail:" >&2
    tail -3 "$dir/console.log" | sed 's/^/  con: /' >&2
    return 0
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
        q1|q1-idle) echo 300 ;;
        q4-?|path-q4-?) echo 900 ;;
        const|resd) echo 240 ;;
        cost-?|det-f?) echo 200 ;;
        path-*) echo 300 ;;
        drift) echo 420 ;;
        *) echo 480 ;;
    esac
}

# expand the group names, then run everything once, one machine set at a time; the analysis
# loop at the end must only see the bare row names
ORDER=()
for exp in "${ROWS[@]}"; do
    case $exp in
        cost)              ;;
        determinism)       ORDER+=(det-f1 det-f2 det-f3) ;;
        table)             ORDER+=() ;;
        # path rows run in the analyse loop below (run/1 and run/2 each), not here
        path-*|q1|q1-idle|q1-quiet|q2|q3|q4-4|q4-7) ;;
        *)                 ORDER+=("path-$exp") ;;
    esac
done
# a path row with the path- prefix is the same row
for i in "${!ROWS[@]}"; do case ${ROWS[$i]} in path-q*) ROWS[$i]="${ROWS[$i]#path-}" ;; esac; done
# the table's bare name is every path row of the plan
[ "${ROWS[*]:-}" = table ] && ROWS=(q1 q1-idle q2 q3 q4-4 q4-7)
echo "== run"
for exp in "${ORDER[@]:-}"; do
    [ ${#ORDER[@]} -eq 0 ] && break
    [ -n "$exp" ] || continue
    case $exp in
        det-f*) args=(--experiment cost --row f) ;;
        cost-?*) args=(--experiment cost --row "${exp#cost-}") ;;
        path-*) args=(--experiment path --row "${exp#path-}") ;;
        *) args=(--experiment "${exp%@}") ;;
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
    renode_run "$exp" "$wall"
done

echo "== analyse"
# a table run analyses every row of the table, otherwise the rows named on the command line
[ "${ROWS[*]:-}" = table ] && ROWS=(q1 q1-idle q2 q3 q4-4 q4-7)
for i in "${!ROWS[@]}"; do ROWS[$i]="${ROWS[$i]#path-}"; done
# A path row reports wall s per virtual s, total instructions and the sample count; the
# sensor checks after each row use the exchange index in A's k column.
# Samples are the A lines the machine logs hold: the burst modes (6, 7) print those at the end
# of the run, mode 2 prints one per read.
path_row() {
    local rowdir="$RESULTS/path-$3" run=$4 m=$2 virtual=$1 row=$3 emit exit_code insn samples
    local dir="$rowdir/run$run"
    local wall=$(awk '{printf "%.1f", $1 - $2}' "$dir/wall.txt" 2> /dev/null)
    wall=${wall:-0}
    exit_code=$(cat "$dir/exit_code" 2> /dev/null)
    emit=$(ls "$dir"/*.emit.txt 2>/dev/null | head -1)
    insn=$(grep -E '^INS[0-9]+=' "$emit" | sed 's/^INS[0-9]*=//' | grep -E '^0x[0-9A-Fa-f]+$' \
        | python3 -c 'import sys; v=[int(l,16) for l in sys.stdin.read().split()]; print(sum(v[:int(sys.argv[1])]))' "$m" 2>/dev/null)
    samples=$(cat "$dir"/n[0-9]*.log 2>/dev/null | grep -c '^A ')
    insn=${insn:-0}
    echo "ROW $row machines=$m wall_s=$wall wall_per_virtual_s=$(awk -v w="$wall" -v v="$virtual" \
        'BEGIN {printf "%.1f", w / (v + 0)}') samples=$samples insn=$insn exit=${exit_code:-none}"
}

# each row twice, the runs land in one row dir as n0.log.1 and n0.log.2 (see renode_run), then
# the sensor check against the exchange index in k
for row in "${ROWS[@]}"; do
        case $row in
            q1|q1-idle) virtual=5 ;;
            q4-*) virtual=5 ;;
            *) virtual=2 ;;
        esac
        dir=$RESULTS/path-$row
        # the row dir is cleared first: renode_run names the logs after the run number, and a
        # stale log from an earlier try would be compared as a second run
        rm -rf "$dir"
        mkdir -p "$dir"
        machines=$(python3 -c 'import sys; sys.path.insert(0, "."); import gen_resc; print(gen_resc.PATH_ROWS[sys.argv[1]]["machines"] + gen_resc.PATH_ROWS[sys.argv[1]].get("idle", 0))' "$row")
        for run in 1 2; do
            rdir="$dir/run$run"
            mkdir -p "$rdir"
            # the feed sits in the out dir the resc resolves "burst.resd" against
            python3 gen_resd.py --kind burst --seconds 12 --out "$rdir/burst.resd" > /dev/null
            resc=$(python3 gen_resc.py --experiment path --row "$row" --seconds "$virtual" --out-dir "$rdir") \
                || { echo "ROW $row-r$run-$virtual resc generation failed"; continue; }
            renode_run "$row-r$run-$virtual" "$(wall_for "path-$row" 2>/dev/null || echo 480)"
            [ -e "$rdir/n0.log" ] || echo "ROW $row-r$run-$virtual no machine log"
            path_row "$virtual" "$machines" "$row" "$run"
            # the markers of the end queries again at the point of the run (the console itself
            # is in the lab log already, see renode_run)
            { echo "--- $row-r$run-$virtual"; grep -E 'Script: (TAG|ERR|INS)|^0x' "$rdir/console.log"; } >&2
            # the machine logs of the row, one per machine, for the identical check
            for log in "$rdir"/n[0-9]*.log; do printf '%s %s %s\n' "$run" "$(basename "$log")" "$(md5sum < "$log" | cut -c1-32)"; done
        done > "$RESULTS/md5-$row.txt"
        # identical: each machine's log is the same in run 1 and run 2
        if [ "$(wc -l < "$RESULTS/md5-$row.txt")" -lt $((2 * machines)) ]; then
            echo "ROW-IDENTICAL $row NO reason=missing"
        elif awk '{k=$2" "$3; c[k]++} END{n=0; for(k in c){if(c[k] != 2) exit 1; n++} exit !(n == '"$machines"')}' "$RESULTS/md5-$row.txt"; then
            echo "ROW-IDENTICAL $row YES md5=$(awk '{print $3}' "$RESULTS/md5-$row.txt" | sort -u | tr '\n' ' ')"
        else
            echo "ROW-IDENTICAL $row NO reason=md5-differ"
        fi
        # sensor rows: every line against the file, in order, once each, then k.awk on timing
        case $row in
            q[234]*)
                for log in "$dir"/run[12]/n[0-9]*.log; do
                    python3 check_burst.py --kind burst --seconds 12 "$log" 2>&1
                    head -3 "$log"; grep '^A ' "$log" | tail -3
                done
                ;;
        esac
done > "$RESULTS/table.txt" 2>&1
cat "$RESULTS/table.txt"