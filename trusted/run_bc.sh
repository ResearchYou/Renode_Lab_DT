#!/usr/bin/env bash
# Build the fake flight computer and the bus controller, run both in Renode for 10 virtual s
# and print the evidence the grader will read.
#
# Environment: LEVEL (scenario level 1 or 2, default 2; built into both the FC app and the BC
# plan, and passed to halo_check.py), FC_DIR (absolute path of the FC app to build, default the
# fake FC fakefc),
# FAKEFC_DELAY_US (answer delay, default 300), QUANTUM (global quantum, default 0.0001),
# WORK (scratch directory, default /tmp/halo), CPU_BUDGET_S (Renode's
# processor seconds, default 600), RENODE_TIMEOUT_S (wall cap, default 1200),
# RENODE_MEMORY_MIB (its memory, default 1100),
# SCI_N (samples per SCI block, default 512), VIRT_S (virtual seconds to run, default 10.1),
# RESC_EXTRA (extra gen_resc.py options, e.g. "--log-level 3").
# Prints one COST line: n, virtual s, wall s and Renode's peak RSS in MiB.
#
# Both apps build for the stock stm32f4_disco board with their own
# boards/stm32f4_disco.overlay (USART1 and USART3). The fake FC's answer delay is its Kconfig
# option CONFIG_FAKEFC_DELAY_US (fakefc/Kconfig); the FC waits for it with k_busy_wait in its bus
# thread, which takes one SYNC at a time (frames 300-302 wait 2500 us, frame 400 gets no answer).
# FC_DIR replaces the fake FC with another Zephyr app (the participant firmware goes here).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"

LEVEL="${LEVEL:-2}"
case "$LEVEL" in
    1|2) ;;
    *) echo "run_bc.sh: LEVEL must be 1 or 2: $LEVEL" >&2; exit 2 ;;
esac

FC_DIR="${FC_DIR:-$HERE/fakefc}"
case "$FC_DIR" in
    /*) ;;
    *) echo "run_bc.sh: FC_DIR must be an absolute path: $FC_DIR" >&2; exit 2 ;;
esac

WORK="${WORK:-/tmp/halo}"
OUT="$WORK/out"
RESC="$WORK/halo.resc"
FAKEFC_DELAY_US="${FAKEFC_DELAY_US:-300}"
QUANTUM="${QUANTUM:-0.0001}"
CPU_BUDGET_S="${CPU_BUDGET_S:-600}" # as in harness/run_eval.sh
RENODE_TIMEOUT_S="${RENODE_TIMEOUT_S:-1200}"
RENODE_MEMORY_MIB="${RENODE_MEMORY_MIB:-1100}"
SCI_N="${SCI_N:-512}"
HALO_PHASE_US="${HALO_PHASE_US:-0}"
case "$HALO_PHASE_US" in
    ''|*[!0-9]*) echo "run_bc.sh: HALO_PHASE_US must be 0..9999: $HALO_PHASE_US" >&2; exit 2 ;;
esac
if [ "$HALO_PHASE_US" -gt 9999 ]; then
    echo "run_bc.sh: HALO_PHASE_US must be 0..9999: $HALO_PHASE_US" >&2
    exit 2
fi
VIRT_S="${VIRT_S:-10.1}"
RESC_EXTRA="${RESC_EXTRA:-}"
LINE_RE='^HALO_EV t=[0-9]+ (sync frame=[0-9]+|hk frame=[0-9]+|hk-orphan frame=[0-9]+|clock$|end |plan sci=[0-9]+|sci-sent block=[0-9]+$|sci-out block=[0-9]+ |cmd id=|ack id=|log part=|trace count=|req op=|drops n=[0-9]+ peak=[0-9]+$)'

echo "HALO_PHASE_US=$HALO_PHASE_US"

rm -rf "$WORK"
mkdir -p "$OUT"

if [ -n "${FC_SHARED_BUILD:-}" ] && [ "$FC_DIR" != "$HERE/fakefc" ]; then
    mkdir -p "$FC_SHARED_BUILD" "$FC_SRC_SHARED"
    while ! mkdir "$FC_SHARED_BUILD.lock" 2>/dev/null; do sleep 0.1; done
    python3 - "$FC_DIR" "$FC_SRC_SHARED" <<'PY'
import filecmp, os, shutil, sys
src, dst = sys.argv[1], sys.argv[2]
for root, _dirs, files in os.walk(src):
    rel = os.path.relpath(root, src)
    target_dir = os.path.join(dst, rel)
    os.makedirs(target_dir, exist_ok=True)
    for name in files:
        s = os.path.join(root, name)
        t = os.path.join(target_dir, name)
        if not os.path.exists(t) or not filecmp.cmp(s, t, shallow=False):
            shutil.copyfile(s, t)
            os.utime(t, None)
PY
    west build -b stm32f4_disco -d "$FC_SHARED_BUILD" "$FC_SRC_SHARED" -- \
        -DCONFIG_HALO_LEVEL="$LEVEL" > "$WORK/build-fc.log" 2>&1 || {
        rmdir "$FC_SHARED_BUILD.lock" 2>/dev/null || true
        tail -30 "$WORK/build-fc.log"
        exit 1
    }
    rmdir "$FC_SHARED_BUILD.lock" 2>/dev/null || true
    mkdir -p "$WORK/b-fc/zephyr"
    cp "$FC_SHARED_BUILD/zephyr/zephyr.elf" "$WORK/b-fc/zephyr/zephyr.elf"
elif [ "$FC_DIR" = "$HERE/fakefc" ]; then
    west build -p always -b stm32f4_disco -d "$WORK/b-fc" "$FC_DIR" -- \
        -DCONFIG_FAKEFC_DELAY_US="$FAKEFC_DELAY_US" -DHALO_SCI_N="$SCI_N" > "$WORK/build-fc.log" 2>&1 || {
        tail -30 "$WORK/build-fc.log"
        exit 1
    }
else
    west build -p always -b stm32f4_disco -d "$WORK/b-fc" "$FC_DIR" -- \
        -DCONFIG_HALO_LEVEL="$LEVEL" > "$WORK/build-fc.log" 2>&1 || {
        tail -30 "$WORK/build-fc.log"
        exit 1
    }
fi
if [ -n "${BC_DIR:-}" ] && [ -d "$BC_DIR" ]; then
    cp -r "$BC_DIR" "$WORK/b-bc"
else
    west build -p always -b stm32f4_disco -d "$WORK/b-bc" bc -- \
        -DHALO_SCI_N="$SCI_N" -DCONFIG_HALO_LEVEL="$LEVEL" \
        > "$WORK/build-bc.log" 2>&1 || {
        tail -30 "$WORK/build-bc.log"
        exit 1
    }
fi

python3 tools/set_phase.py "$WORK/b-bc/zephyr/zephyr.elf" "$HALO_PHASE_US"
python3 tools/gen_resc.py --fc-elf "$WORK/b-fc/zephyr/zephyr.elf" \
    --bc-elf "$WORK/b-bc/zephyr/zephyr.elf" --out "$OUT" --resc "$RESC" --quantum "$QUANTUM" \
    --seconds "$VIRT_S" $RESC_EXTRA

start_s=$(date +%s.%N)
set +e
/usr/bin/time -v -o "$WORK/time.txt" python3 tools/run_renode.py "$RESC" "$WORK/renode.log" --timeout "$RENODE_TIMEOUT_S" \
    --cpu-budget "$CPU_BUDGET_S" --memory-mib "$RENODE_MEMORY_MIB" \
    --dump "$OUT" --output-mib 64 --out "$WORK/run.json"
rc=$?
set -e
end_s=$(date +%s.%N)
WALL_S=$(awk -v a="$start_s" -v b="$end_s" 'BEGIN { printf "%.2f", b - a }')
PEAK_KIB=$(awk -F': ' '/Maximum resident set size/ { print $2 }' "$WORK/time.txt")
CPU_S=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["cpu_seconds"])' "$WORK/run.json" || true)
echo "COST n=$SCI_N virt_s=$VIRT_S wall_s=$WALL_S cpu_s=${CPU_S:-?} peak_mib=$(( ${PEAK_KIB:-0} / 1024 ))"

echo "renode rc=$rc wall_s=$WALL_S"
grep -iE "error|exception" "$WORK/renode.log" | sed 's/^/renode: /' | head -20 || true

LOG="$OUT/bc-evidence.log"
if [ ! -s "$LOG" ]; then
    echo "== no evidence log, FC console (first 30 lines)"
    head -30 "$OUT/fc-console.log" 2>/dev/null || true
    echo "== renode log (first 30 lines)"
    head -30 "$WORK/renode.log"
    exit 1
fi

# Corruption that keeps a line's shape (a quantum of 10 us mixes the last byte of two back to
# back lines) has no newline, so filter the file into the lines the checks read.
GOOD="$WORK/evidence-clean.log"
grep -E "$LINE_RE" "$LOG" > "$GOOD" || true

# Count, min, median and max of the HK lat values of the lines whose frame matches $2.
lat_stats() {
    awk -v pattern="$2" '
        match($0, / frame=[0-9]+ /) { frame = substr($0, RSTART + 7, RLENGTH - 8) + 0 }
        match($0, / lat=[0-9]+ /) && frame ~ pattern {
            print substr($0, RSTART + 5, RLENGTH - 6) + 0
        }' |
        sort -n |
        awk -v what="$1" '
            { v[++n] = $1 }
            END {
                if (n == 0) { printf "%s: no usable frame\n", what; exit }
                printf "%s: n=%d min=%d median=%d max=%d\n", what, n, v[1], v[int((n + 1) / 2)], v[n]
            }'
}

echo "== evidence lines: $(wc -l < "$LOG"), of them $(wc -l < "$GOOD") well formed"
echo "== log: $LOG, FC console: $OUT/fc-console.log"
echo "== clock lines"
grep -E ' clock$' "$GOOD" || echo "(none)"
echo "== latency frames 1-299"
lat_stats "frames 1-299" '^(1|[1-9][0-9]?|1[0-9][0-9]|2[0-9][0-9])$' < "$GOOD"
echo "== latency frames 303-990 except 400 and 500"
lat_stats "frames 303-990 sans 400, 500" '^([3-9][0-9][0-9]|990)$' < "$GOOD"
echo "== line counts (well formed)"
for kind in sync hk hk-orphan clock; do
    echo "$kind: $(grep -cE "^HALO_EV t=[0-9]+ $kind( |\$)" "$GOOD" || true)"
done
echo "== frames 299-303, 400, 500"
grep -E '^HALO_EV t=[0-9]+ (hk|hk-orphan) frame=(299|30[0-3]|400|500) ' "$GOOD" || echo "(none)"
echo "== plan"
grep -E ' plan ' "$GOOD" || echo "(none)"
echo "== science counts"
echo "sci-sent: $(grep -cE '^HALO_EV t=[0-9]+ sci-sent ' "$GOOD" || true)"
echo "sci-out: $(grep -cE '^HALO_EV t=[0-9]+ sci-out ' "$GOOD" || true)"
echo "ok=0: $(grep -c ' ok=0 ' "$GOOD" || true)"
echo "== sci-out of blocks 9-11"
grep -E '^HALO_EV t=[0-9]+ sci-out block=(9|1[01]) ' "$GOOD" || echo "(none)"
echo "== sci-out latency"
grep -oE '^HALO_EV t=[0-9]+ sci-out block=[0-9]+ lat=[0-9]+ ' "$GOOD" |
    awk '{ print substr($5, 5) + 0 }' 2>/dev/null |
    sort -n |
    awk '{ v[++n] = $1 }
        END {
            if (n == 0) { print "sci-out lat: no usable block"; exit }
            printf "sci-out lat: n=%d min=%d median=%d max=%d\n", n, v[1], v[int((n + 1) / 2)], v[n]
        }' || true
echo "== end line"
grep -E ' end ' "$GOOD" || echo "(none)"
echo "== drops"
grep -E '^HALO_EV t=[0-9]+ drops ' "$GOOD" || echo "(none)"
echo "== first 5"
head -5 "$GOOD"
echo "== last 5"
tail -5 "$GOOD"
echo "== checks (clean log)"
# The ending is read from the log as it is, before the filter: an unfinished run gets no other line.
if python3 tools/run_end.py "$WORK/run.json" "$LOG"; then
    python3 tools/halo_check.py "$GOOD" --level "$LEVEL" ${HALO_RESULTS:+--results "$HALO_RESULTS"} || true
fi

