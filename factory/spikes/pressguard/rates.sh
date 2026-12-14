#!/usr/bin/env bash
# Rates probe (review): what the five-machine run costs with a fixed 2 kHz tick, without a log
# line per frame, and with every period doubled. All five machines, quantum 100 us, 5 virtual s,
# one Renode at a time. Run from a copy of this folder at /tmp/p:
#   cp -r /work/pg /tmp/p && cd /tmp/p && bash rates.sh
set -uo pipefail
cd /tmp/p || exit 1
R=/tmp/r
mkdir -p "$R"
TICK2K="-DCONFIG_TICKLESS_KERNEL=n -DCONFIG_SYS_CLOCK_TICKS_PER_SEC=2000"
SLOW="-DOUT_PERIOD_US=8000u -DINPUT_PERIOD_US=8000u -DXSTATE_PERIOD_US=4000u -DCH_SCAN_US=4000u"

build() { # name cmake-args extra-cflags
    # shellcheck disable=SC2086
    west build -p always -b stm32f4_disco -d "/tmp/b-$1" node -- $2 -DEXTRA_CFLAGS="$3" \
        > "/tmp/b-$1.log" 2>&1 || { grep -E 'error' "/tmp/b-$1.log" | head; tail -5 "/tmp/b-$1.log"; return 1; }
    echo "built $1: $(grep -hE '^CONFIG_(TICKLESS_KERNEL|SYS_CLOCK_TICKS_PER_SEC)=' "/tmp/b-$1/zephyr/.config" | tr '\n' ' ')"
}

cell() { # name
    local dir="$R/$1" start wall
    mkdir -p "$dir"
    python3 gen_resc.py --experiment base --quantum-us 100 --seconds 5 --stop 6 \
        --elf "/tmp/b-$1/zephyr/zephyr.elf" --out-dir "$dir" --machines n0,n1,n2,n3,n4 || return 1
    start=$(date +%s.%N)
    /usr/bin/time -v -o "$dir/time.txt" timeout 1500 renode --disable-xwt --console "$dir/spike.resc" \
        > "$dir/renode.out" 2>&1
    wall=$(echo "$(date +%s.%N) - $start" | bc)
    printf 'cell %s wall=%.1f per_vs=%.2f peak_kb=%s errors=%s\n' "$1" "$wall" "$(echo "$wall / 5" | bc -l)" \
        "$(awk -F': ' '/Maximum resident/ {print $2}' "$dir/time.txt")" \
        "$(grep -c 'error executing' "$dir/renode.out")"
    for n in n0 n1 n3; do
        echo "  $n lines=$(grep -c . "$dir/$n.log") last RXSTAT: $(grep ' RXSTAT ' "$dir/$n.log" | tail -2 | tr '\n' ' ')"
    done
    echo "  n2 $(grep ' LOAD ' "$dir/n2.log" | tail -1)  n3 $(grep ' LOAD ' "$dir/n3.log" | tail -1)"
}

# CELLS picks a subset (default: all six).
CELLS="${CELLS:-base tick2k nolog slow slownolog slowev}"
for c in $CELLS; do
    case "$c" in
    base) build base "" "" ;;
    tick2k) build tick2k "$TICK2K" "" ;;
    nolog) build nolog "$TICK2K" "-DLOG_FRAMES=0" ;;
    slow) build slow "$TICK2K" "$SLOW" ;;
    slownolog) build slownolog "$TICK2K" "$SLOW -DLOG_FRAMES=0" ;;
    slowev) build slowev "$TICK2K" "$SLOW -DLOG_FRAMES=0 -DLOG_NET_FRAMES=1" ;;
    esac || exit 1
done
for c in $CELLS; do cell "$c"; done
