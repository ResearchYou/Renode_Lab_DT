#!/usr/bin/env bash
# Build the fake flight computer and the bus controller, run both in Renode for 10 virtual s
# and print the evidence the grader will read.
#
# Environment: FAKEFC_DELAY_US (answer delay, default 300), QUANTUM (global quantum, default
# 0.0001), WORK (scratch directory, default /tmp/halo), RENODE_TIMEOUT_S (wall cap, default 300),
# SCI_N (samples per SCI block, default 2048), VIRT_S (virtual seconds to run, default 10.05),
# RESC_EXTRA (extra gen_resc.py options, e.g. "--log-level 3").
# Prints one COST line: n, virtual s, wall s and Renode's peak RSS in MiB.
#
# Both apps build for the stock stm32f4_disco board with their own
# boards/stm32f4_disco.overlay (USART1 and USART3). The fake FC's answer delay is its Kconfig
# option CONFIG_FAKEFC_DELAY_US (fakefc/Kconfig); the FC waits for it with k_busy_wait in its bus
# thread, which takes one SYNC at a time (frames 300-302 wait 2500 us, frame 400 gets no answer).
set -euo pipefail

cd "$(dirname "$0")"

WORK="${WORK:-/tmp/halo}"
OUT="$WORK/out"
RESC="$WORK/halo.resc"
FAKEFC_DELAY_US="${FAKEFC_DELAY_US:-300}"
QUANTUM="${QUANTUM:-0.0001}"
RENODE_TIMEOUT_S="${RENODE_TIMEOUT_S:-300}"
SCI_N="${SCI_N:-2048}"
VIRT_S="${VIRT_S:-10.05}"
RESC_EXTRA="${RESC_EXTRA:-}"
LINE_RE='^HALO_EV t=[0-9]+ (sync frame=[0-9]+|hk frame=[0-9]+|hk-orphan frame=[0-9]+|clock$|end |plan sci=[0-9]+$|sci-sent block=[0-9]+$|sci-out block=[0-9]+ )'

rm -rf "$WORK"
mkdir -p "$OUT"

west build -p always -b stm32f4_disco -d "$WORK/b-fakefc" fakefc -- \
    -DCONFIG_FAKEFC_DELAY_US="$FAKEFC_DELAY_US" -DHALO_SCI_N="$SCI_N" > "$WORK/build-fakefc.log" 2>&1 || {
    tail -30 "$WORK/build-fakefc.log"
    exit 1
}
west build -p always -b stm32f4_disco -d "$WORK/b-bc" bc -- \
    -DHALO_SCI_N="$SCI_N" > "$WORK/build-bc.log" 2>&1 || {
    tail -30 "$WORK/build-bc.log"
    exit 1
}

python3 tools/gen_resc.py --fc-elf "$WORK/b-fakefc/zephyr/zephyr.elf" \
    --bc-elf "$WORK/b-bc/zephyr/zephyr.elf" --out "$OUT" --resc "$RESC" --quantum "$QUANTUM" \
    --seconds "$VIRT_S" $RESC_EXTRA

start_s=$(date +%s.%N)
set +e
/usr/bin/time -v -o "$WORK/time.txt" timeout "$RENODE_TIMEOUT_S" renode --disable-xwt --console \
    -e "include @$RESC" < /dev/null > "$WORK/renode.log" 2>&1
rc=$?
set -e
end_s=$(date +%s.%N)
WALL_S=$(awk -v a="$start_s" -v b="$end_s" 'BEGIN { printf "%.2f", b - a }')
PEAK_KIB=$(awk -F': ' '/Maximum resident set size/ { print $2 }' "$WORK/time.txt")
echo "COST n=$SCI_N virt_s=$VIRT_S wall_s=$WALL_S peak_mib=$(( ${PEAK_KIB:-0} / 1024 ))"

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
echo "== first 5"
head -5 "$GOOD"
echo "== last 5"
tail -5 "$GOOD"