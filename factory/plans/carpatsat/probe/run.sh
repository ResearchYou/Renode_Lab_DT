#!/bin/bash
# MRAM (the stock platform's external-bus memory at 0x60000000) over power cuts, then the watchdog.
set -u
P=/work/p; O=/tmp/o; mkdir -p $O
grep -nE '0x60000000|iwdg' /opt/renode/platforms/cpus/stm32f4.repl
west build -p always -b stm32f4_disco -d /tmp/b $P/fw > /tmp/b.log 2>&1 || { tail -30 /tmp/b.log; exit 1; }
cat > $O/p.resc <<'R'
mach create "obc"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
macro reset "sysbus LoadELF @/tmp/b/zephyr/zephyr.elf; sysbus.nvic Frequency 168000000"
runMacro $reset
sysbus.usart2 CreateFileBackend @/tmp/o/n0.log true
emulation RunFor "00:00:01.000000"
machine Reset
emulation RunFor "00:00:01.000000"
machine Reset
emulation RunFor "00:00:09.000000"
sysbus ReadDoubleWord 0x60000000
quit
R
timeout 300 renode --disable-xwt --console -e "include @/tmp/o/p.resc" > /tmp/r.log 2>&1 < /dev/null
echo "== rc=$?"; grep -iE 'error|exception|could not|watchdog|reset' /tmp/r.log | head -20; tail -3 /tmp/r.log
cat $O/n0.log
