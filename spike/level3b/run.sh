#!/usr/bin/env bash
# What the cluster job runs: `bash /work/l3/run.sh <q1|reset|ref21>`.
# Sources are copied to /tmp/l3 because the .resc paths point there.
set -uo pipefail

HERE=/work/l3
WORK=/tmp/l3
rm -rf "$WORK"
cp -r "$HERE" "$WORK"
cd "$WORK"

Q="$1"
ELF=$WORK/build/token.elf
UART=$WORK/uart.txt

check_elf_end() {
    echo "=== size"
    arm-none-eabi-size "$ELF"
    arm-none-eabi-objdump -h "$ELF" | grep -E ' \.(text|data) '
}

build() {
    make -C "$WORK/firmware" BUILDDIR="$WORK/build" DEFS="${DEFS:-}" >"$WORK/build.log" 2>&1 || { tail -20 "$WORK/build.log"; exit 1; }
    check_elf_end
}

renode_run() {
    echo "=== build done"
    echo "=== renode start"
    timeout 120 renode --disable-xwt --console -e "include @$1" < /dev/null >"$WORK/console.log" 2>&1
    echo "=== console"
    # The check results are printed on stdout and can lose against the exit.
    echo "=== monitor echo"
    sed "s/\\x1b\\[[0-9;]*m//g" "$WORK/console.log" | grep -a "RESET NOW\|LoadELF\|CHECKED\|RESUME"
    echo "CHECKED lines=$(grep -ac 'MOCK_USB_HOST: CHECKED' "$WORK/console.log")"
    sed 's/\x1b\[[0-9;]*m//g' "$WORK/console.log" | tail -30
    echo "=== uart"
    cat "$UART" 2>/dev/null
    echo "=== host log"
    grep -aE 'MOCK_USB_HOST: (HOLD|RESUME)' "$WORK/console.log" | sed 's/.*MOCK_USB_HOST: //'
    grep -a "MOCK_USB_HOST:" "$WORK/renode.log" 2>/dev/null
    echo "checks OK=$(grep -ac 'MOCK_USB_HOST: CHECK .* OK' "$WORK/renode.log")"
    echo "checks FAIL=$(grep -ac 'MOCK_USB_HOST: CHECK .* FAIL' "$WORK/renode.log")"
}

case "$Q" in
    q1)
        DEFS=-DQ1_PROBE build
        renode_run "$WORK/run_q1.resc"
        ;;
    reset)
        build
        sed "s#{elf}#$ELF#" "$WORK/run_reset.resc" >"$WORK/run_reset_main.resc"
        renode_run "$WORK/run_reset_main.resc"
        ;;
    ref21)
        build
        make -C "$WORK/ref21" BUILDDIR="$WORK/build/ref21" TARGET=ref21 >"$WORK/ref21.log" 2>&1 || { tail -20 "$WORK/ref21.log"; exit 1; }
        arm-none-eabi-size "$WORK/build/ref21/ref21.elf"
        sed "s#{elf}#$WORK/build/ref21/ref21.elf#" "$WORK/run_reset.resc" >"$WORK/run_reset_ref21.resc"

        renode_run "$WORK/run_reset_ref21.resc"
        ;;
    debug)
        build
        sed "s#{elf}#$ELF#" "$WORK/run_debug.resc" >"$WORK/run_debug_main.resc"
        renode_run "$WORK/run_debug_main.resc"
        ;;
    watch)
        build
        sed "s#{elf}#$ELF#" "$WORK/run_watch.resc" >"$WORK/run_watch_main.resc"
        renode_run "$WORK/run_watch_main.resc"
        sed 's/\x1b\[[0-9;]*m//g' "$WORK/console.log" | grep -a "WATCH\|watchpoint\|W_POINT\|AddWatchpoint" | head -20
        echo "WATCH lines=$(grep -ac 'WATCH' "$WORK/console.log")"
        echo "checks OK=$(grep -ac 'MOCK_USB_HOST: CHECK .* OK' "$WORK/renode.log")"
        ;;
    *)
        echo "usage: run.sh <q1|reset|ref21|watch|debug>" >&2
        exit 2
        ;;
esac