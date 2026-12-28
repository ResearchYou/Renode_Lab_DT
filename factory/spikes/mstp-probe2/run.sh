#!/bin/bash
# bn02, inside a pod: bash /work/p/run.sh ROW...   ROW = name:kind:seed:method:wrong
# One build, then one Renode run per row, each with a wall timeout by pid (timeout(1)).
set -u
O=/workspace/output; P=/work/p; mkdir -p $O
west build -p always -b stm32f4_disco -d /tmp/b $P/fw > $O/build.log 2>&1 || { echo BUILD_FAIL; tail -30 $O/build.log; exit 1; }
echo BUILD_OK
for row in "$@"; do
  IFS=: read -r name kind seed method wrong <<< "$row"
  python3 -B $P/gen_plan.py $kind $seed > $O/$name.plan
  secs=$(awk '$1=="end_us"{printf "%.6f", $2/1e6+0.01}' $O/$name.plan)
  cat > /tmp/$name.resc <<R
include @$P/BusPeer.cs
logLevel 3
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
sysbus.nvic Frequency 168000000
machine LoadPlatformDescriptionFromString "bus: Miscellaneous.BusPeer @ sysbus 0x50000000"
sysbus LoadELF @/tmp/b/zephyr/zephyr.elf
sysbus.uart4 CreateFileBackend @$O/$name.console true
sysbus.bus LogPath "$O/$name.bus.log"
sysbus.bus Mode $((method + 256 * wrong))
sysbus.bus Plan "$O/$name.plan"
emulation SetGlobalQuantum "00:00:00.000100"
emulation SetGlobalAdvanceImmediately true
emulation SetGlobalSerialExecution true
emulation RunFor "00:00:$secs"
sysbus.bus Finish
quit
R
  /usr/bin/time -o $O/$name.time -f "wall=%es user=%Us sys=%Ss maxrss=%MkB" timeout 400 \
    renode --disable-xwt --console --plain -e "include @/tmp/$name.resc" < /dev/null > $O/$name.renode.log 2>&1
  rc=$?
  echo "== $row rc=$rc $(tail -1 $O/$name.time) lines=$(wc -l < $O/$name.bus.log 2>/dev/null) md5=$(md5sum < $O/$name.bus.log 2>/dev/null | cut -c1-12)"
  grep -a PROBE $O/$name.console
  grep -aE "BUS_PEER|BUS PLAN|error CS|\[ERROR\]" $O/$name.renode.log | head -6
done
