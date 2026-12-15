#!/usr/bin/env bash
# Builds the spike firmware and runs the questions. Usage: run_spike.sh TMPDIR [PRECISE]
# TMPDIR holds the CSVs, the .rescs and the Renode logs. Modes: 1 idle loop, 2 PWM, 4 closed
# loop. Q4 runs when FLY=1, the TIM3/NVIC method probes when PROBE=1.
set -uo pipefail
OUT="${1:?usage: run_spike.sh TMPDIR [PRECISE]}"
PRECISE="${2:-0}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# /tmp/out stays fixed across runs: the .resc names it and the capture below reads it.
mkdir -p "$OUT/elf" "$OUT/runs" /tmp/run /tmp/out
ELF="/tmp/out/fc"
export ELF
mkdir -p /tmp/out /tmp/run
: > "$ELF"

DATE_S() { date '+%F %T'; }
echo "== tmp: $(ls -la /tmp/run /tmp/out | tr '\n' '|')"

t_us() { date +%s%6N; }

# renode_run NAME RESC WALL_TIMEOUT_S: leaves $OUT/runs/NAME/{out.txt,mem_kb,uart.txt,plant.csv}.
# Peak memory is Renode's own VmHWM, measured by `time -v`; the old /proc walk read the
# `timeout` wrapper (about 1.6 MB).
renode_run() {
    local name="$1" resc="$2" to="$3" rc
    mkdir -p "$OUT/runs/$name"
    timeout "$to" /usr/bin/time -v -o "$OUT/runs/$name/time.txt" \
        renode --disable-xwt --console -e "include @$resc" < /dev/null > "$OUT/runs/$name/raw.txt" 2>&1
    rc=$?
    awk '/Maximum resident set size/ {print $NF}' "$OUT/runs/$name/time.txt" > "$OUT/runs/$name/mem_kb"
    sed 's/\x1b\[[0-9;]*m//g' "$OUT/runs/$name/raw.txt" > "$OUT/runs/$name/out.txt"
    if [ -f /tmp/out/uart.txt ]; then
        cp /tmp/out/uart.txt "$OUT/runs/$name/uart.txt"
        rm -f /tmp/out/uart.txt
    fi
    if [ -f /tmp/run/plant.csv ]; then
        cp /tmp/run/plant.csv "$OUT/runs/$name/plant.csv"
        cp /tmp/run/plant.csv /tmp/run/$name.csv # TEMP per-case copy
        rm -f /tmp/run/plant.csv
        rm -f /tmp/run/plant.csv
    fi
    if [ -n "${RENODE_DEBUG:-}" ]; then
        echo "-- renode out $name (rc=$rc)"
        tail -60 "$OUT/runs/$name/out.txt" | cut -c1-250
    fi
    echo "$name" > "$OUT/runs/$name/.keep"
    return "$rc"
}

# Renode exits 0 even after a failed line, so the run fails on these strings.
faults() {
    if grep -qE "error executing|Could not|compilation errors" "$OUT/runs/$1/out.txt"; then
        echo "== CASE $1 faults:"
        grep -hE "error executing|Could not|compilation errors|error CS[0-9]+" "$OUT/runs/$1/out.txt" | head -5
        return 1
    fi
    echo "== CASE $1 faults: $(grep -cE 'error executing|Could not|compilation errors' "$OUT/runs/$1/out.txt")"
}

# run_case NAME MODE SEED SECONDS WALL_TIMEOUT_S
run_case() {
    local name="$1" mode="$2" seed="$3" secs="$4" to="$5" t0 t1 rc wall rps
    bash "$HERE/gen_resc.sh" "$OUT/$name.resc" "$mode" "$seed" "$secs" || echo "== CASE $name: gen_resc failed"
    t0=$(t_us)
    renode_run "$name" "$OUT/$name.resc" "$to"
    rc=$?
    t1=$(t_us)
    wall=$(awk -v a="$t0" -v b="$t1" 'BEGIN{printf "%.2f", (b-a)/1e6}')
    rps=$(awk -v w="$wall" -v s="$secs" 'BEGIN{printf "%.1f", w/s}')
    echo "== CASE $name mode=$mode seed=$seed secs=$secs rc=$rc wall=$wall wall_per_vs=$rps mem_kb=$(cat "$OUT/runs/$name/mem_kb")"
    # `lab run` copies only the log back; these markers carry the evidence in it.
    echo "@@CSV $name $(sed -n '2p' "$OUT/runs/$name/plant.csv")"
    if [ -n "${PLANT_DEBUG:-}" ]; then
        echo "-- plant log $name, Q2 step and CCR rows:"
        grep -E "Q2 step" "$OUT/runs/$name/uart.txt" | sed 's/^/uart: /'
        awk -F, -v a="$OUT/runs/$name/plant.csv" 'BEGIN{}' ; sed -n '118,136p' "$OUT/runs/$name/plant.csv" | sed 's/^/csv: /'
    fi
    if faults "$name"; then echo "== CASE $name ok"; fi
}

# build NAME APP_MODE CONF: leaves $OUT/elf/NAME
build() {
    local name="$1" mode="$2" conf="$3"
    west build -p always -b stm32f4_disco -d "$OUT/b-$name" "$HERE/fc" \
        -- -DEXTRA_CONF_FILE="$conf" -DCONFIG_APP_MODE="$mode" > "$OUT/b-$name.log" 2>&1 || {
        grep -E "error|warning" "$OUT/b-$name.log" | head -20
        tail -20 "$OUT/b-$name.log"
        return 1
    }
    cp "$OUT/b-$name/zephyr/zephyr.elf" "$OUT/elf/$name"
    echo "== built $name: $(grep -hE '^CONFIG_(SYS_CLOCK_TICKS_PER_SEC|TICKLESS_KERNEL)=' "$OUT/b-$name/zephyr/.config" | tr '\n' ' ')"
}

use_elf() { cp "$OUT/elf/$1" "$ELF"; }

csv_summary() {
    awk -F, 'NR>2 { if ($1 != p + 10000) bad++; if (NF != 9) badnf++; c[$4","$5","$6","$7]++ } { p=$1 }
        END { printf "lines=%d tstep_not_10000=%d bad_nf=%d uniform_rows=%d\n", NR, bad+0, badnf+0, c["1000,1000,1000,1000"]+0 }' \
        "$OUT/runs/$1/plant.csv"
}
csv_at() { awk -F, -v a="$2" '$1<=a { z=$2; t=$1 } END { printf "t=%d z=%.3f", t, z }' "$OUT/runs/$1/plant.csv"; }
csv_mean() {
    awk -F, -v c="$2" -v a="$3" -v b="$4" '$1>=a && $1<=b { s+=$c; n++ } END { printf "%.3f", n ? s/n : 0 }' \
        "$OUT/runs/$1/plant.csv"
}
csv_pulses() { awk -F, -v a="$2" '$1>=a { printf "%d,", $4 }' "$OUT/runs/$1/plant.csv" | head -c 400; }
# The row of the first firmware write of the ramp, with SIM=t. SIM=t only gives 1000 us to the
# four channels (the fly image's Q2 start), so the first non-off row is the ramp; in the q2 app
# u0 is 0 before the first TIM3 write, so any row from SIM on marks the ramp start.
pwm_on_us() {
    local f="$OUT/runs/$1/plant.csv" a="${2:-0}" # awk -v skips the next word on an empty var
    if [ -n "${SIM:-}" ]; then
        awk -F, -v a="$a" '$1>=a && $4+0 != 1000 { print $1; exit }' "$f"
    else
        awk -F, -v a="$a" '$1>=a { print $1; exit }' "$f"
    fi
}
q2_rows() { awk -F, -v a="$2" -v b="$(($2 + 20000))" '$1>=a && $1<=b { printf "%s %s,%s,%s,%s | ", $1, $4, $5, $6, $7 }' "$OUT/runs/$1/plant.csv"; }
# Every set a Q2 step line prints must show in the CSV within 10 ms of the ramp start, in
# uart order; the two rounds revisit step 0 to 3, so the window grows by one step each 100 ms.
q2_check() {
    local start ok=0 bad=0 want got i=0
    start=$(pwm_on_us "$1" "${2:-0}")
    printf 'K2 ramp started at t_us=%s\n' "$start"
    [ -n "$start" ] || { echo "the first ramp set never reached the CSV"; return 1; }
    while read -r line; do
        want="${line#*pulses=}"
        got=$(awk -F, -v a="$start" -v b="$(($start + 10000 + i * 100000))" -v w="${want// /,}" \
            '$1>=a && $1<=b && $4","$5","$6","$7==w { print $1; exit }' "$OUT/runs/$1/plant.csv")
        if [ -n "$got" ]; then ok=$((ok + 1)); echo "Q2 hit want=$want at $got"; else bad=$((bad + 1)); echo "Q2 MISS want=$want"; fi
        i=$((i + 1))
    done < <(grep -E "^Q2 step=" "$OUT/runs/$1/uart.txt")
    echo "steps=$((ok + bad)) matched=$ok missed=$bad"
}

cat > "$OUT/precise.conf" <<CONF
CONFIG_TICKLESS_KERNEL=n
CONFIG_SYS_CLOCK_TICKS_PER_SEC=2000
CONF
printf 'CONFIG_LOG=n\nCONFIG_PWM=y\n' >> "$OUT/precise.conf"
case "$PRECISE" in
1) printf 'CONFIG_PM=y\nCONFIG_PM_DEVICE=y\nCONFIG_PM_MIN_RESIDENCY_SUSPEND_TICKS=1\n' >> "$OUT/precise.conf" ;;
2) printf 'CONFIG_SYS_POWER=y\nCONFIG_PM=y\n' >> "$OUT/precise.conf" ;;
esac
# The acceptance command sets RENODE_DEBUG=1; the run then prints Renode's own output.
echo "== config: $(tr '\n' ' ' < "$OUT/precise.conf")"

echo "== build"
build q1 1 "$OUT/precise.conf" || { echo "== BUILD FAILED"; exit 1; }
build q2 2 "$OUT/precise.conf" || { echo "== BUILD FAILED"; exit 1; }
if [ "${FLY:-0}" = 1 ]; then build fly 14 "$OUT/precise.conf" || { echo "== BUILD FAILED"; exit 1; }; fi

if [ "${PROBE:-0}" = 1 ]; then
    for dev in timers3 nvic; do
        echo "-- sysbus.$dev methods:"
        printf 'mach create "m"\nmachine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl\nsysbus.%s\nquit\n' \
            "$dev" > "$OUT/p-$dev.resc"
        timeout 60 renode --disable-xwt --console -e "include @$OUT/p-$dev.resc" </dev/null 2>&1 |
            sed 's/\x1b\[[0-9;]*m//g' > "$OUT/p-$dev.out"
        grep -E "^ - " "$OUT/p-$dev.out" | head -40
        grep -E "error|Could not|Unrecognized|does not" "$OUT/p-$dev.out" | head -3 | cut -c1-200
    done
fi

use_elf q1
run_case q1 1 1234 3 300
grep -E "^Q1 " "$OUT/runs/q1/uart.txt" | tail -4
grep -E "RUN_END|start" "$OUT/runs/q1/out.txt" | cut -c1-200
echo "== Q1 csv: $(csv_summary q1)"

rm -f /tmp/run/plant.csv # a Q1 run that wrote no CSV leaves its rows behind
if [ "${FLY:-0}" = 1 ]; then
    # The fly image serves Q2 too: it starts every channel with the TIM3 probe (SIM=t), and
    # the ramp goes on from there.
    use_elf fly
    run_case q2 14 1234 3 300
    SIM=t
else
    use_elf q2
    run_case q2 2 1234 3 300
fi
grep -E "^Q2 |^qdfc" "$OUT/runs/q2/uart.txt" | head -14
echo "== Q2 csv, pulses t=1.0 s on: $(csv_pulses q2 1000000)"
printf 'K2 check (ramp row %s, first rows %s):\n' "$(pwm_on_us q2)" "$(awk -F, 'NR>1 && NR<=4 {printf "%s ", $1}' "$OUT/runs/q2/plant.csv")"
q2_check q2

if [ "${FLY:-0}" = 1 ]; then
    use_elf fly
    if [ "${FLY_SECS:-50}" != 50 ]; then
        # Q4 step 1: the short run, to see whether the loop arms and flies at all.
        # The .resc is mode 4, so the ELF must be the mode 4 fly image, not the mode 14 q2 one.
        build q4x 4 "$OUT/precise.conf" || { echo "== BUILD FAILED"; exit 1; }
        use_elf q4x
        run_case q4s 4 1234 "$FLY_SECS" 600
        grep -iE "pwm|SR |PLANT|error" "$OUT/runs/q4s/out.txt" | head -20 | cut -c1-200
        grep -hE "Q2 tim3|Q1 t=2900|PWM set failed" "$OUT/runs/q1/uart.txt" "$OUT/runs/q4s/uart.txt" 2>/dev/null | head -4
        for a in 1000000 3000000; do echo "== Q4 short pulses at ${a} us: $(csv_pulses q4s "$a")"; done
        grep -aE "^(Q4 |Q2 step|Q2 final)" "$OUT/runs/q4s/uart.txt" | head -14
        echo "== Q4 uart bytes=$(stat -c %s "$OUT/runs/q4s/uart.txt" 2>/dev/null)"
        grep -aoE "PLANT: 0.400s [^|]*|qdfc mode=[0-9]+" "$OUT/runs/q4s/uart.txt" | head -2
        echo "== Q4 short z per second, u0, baro_reg: $(awk -F, 'NR>1 && $1 % 1000000 == 0 { printf "%d:z=%s,u0=%s,baro=%s ", $1/1000000, $2, $4, $9 }' "$OUT/runs/q4s/plant.csv")"
        grep -E "baro|RC_ARM|alt" "$OUT/runs/q4s/uart.txt" | head -6
        echo "== Q4 plant: $(grep -E 'PLANT: .*(bus |LATENCY|end)' "$OUT/runs/q4s/out.txt" | cut -c1-120 | tr '\n' '|')"
        echo "== Q4 first PWMDBG, z: $(grep -E 'PWMDBG' "$OUT/runs/q4s/out.txt" | head -25 | cut -c1-120 | tr '\n' '|')"
        echo "== Q4 z rows: $(awk -F, 'NR>1 && NR<=60 { printf "%s:%s ", $1, $2 }' "$OUT/runs/q4s/plant.csv")"
    else
    build q4x 4 "$OUT/precise.conf" || { echo "== BUILD FAILED"; exit 1; }
    use_elf q4x
    run_case q4a 4 1234 50 1500
    run_case q4b 4 1234 50 1500
    if cmp -s "$OUT/runs/q4a/plant.csv" "$OUT/runs/q4b/plant.csv"; then
        echo "== Q4 csv identical between the two runs: yes"
    else
        echo "== Q4 csv identical between the two runs: no"
    fi
    for a in 5000000 10000000 20000000 50000000; do echo "== Q4 z at $(csv_at q4a "$a")"; done
    echo "== Q4 csv: $(csv_summary q4a)"
    for w in "5000000 8000000" "12000000 14000000" "22000000 26000000"; do
        set -- $w
        echo "== Q4 hold window $1..$2 us: mean z=$(csv_mean q4a 2 "$1" "$2")"
    done
    grep -hE "RUN_END|LATENCY" "$OUT/runs/q4a/out.txt" "$OUT/runs/q4b/out.txt" | cut -c1-250
    grep -E "gust|buoy|brownout|stuck|RC_ARM" "$OUT/runs/q4a/out.txt" | head -12
    grep -E "^Q4 " "$OUT/runs/q4a/uart.txt" | head -8
    grep -E "^Q4 " "$OUT/runs/q4a/uart.txt" | head -8
    echo "== Q4 z per second (t_s:z_m): $(awk -F, 'NR>1 && $1 % 1000000 == 0 { printf "%d:%.2f ", $1/1000000, $2 }' "$OUT/runs/q4a/plant.csv")"
    echo "== Q4b pulses at 15 s: $(csv_pulses q4b 15000000)"
    echo "== Q4 u0..u3 at 15 s: $(awk -F, 'NR>1 && $1 >= 15000000 { printf "%s ", $4","$5","$6","$7; exit }' "$OUT/runs/q4a/plant.csv")"
    fi
fi

DATE_S; echo "== end"
exit 0