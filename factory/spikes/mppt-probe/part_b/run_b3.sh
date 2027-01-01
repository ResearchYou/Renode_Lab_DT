#!/bin/bash
# B3 inside a pod: bash /work/p/run_b3.sh
set -u
O=/workspace/output; P=/work/p; mkdir -p $O
B=/tmp/b3
if ! west build -p always -b stm32f4_disco -d $B $P/fw_b3 > $O/build_b3.log 2>&1; then
  echo "B3 BUILD_FAIL"; tail -30 $O/build_b3.log; exit 1
fi
echo "B3 build ok"

run_row() {
  name=$1; plan=$2; secs=$3
  cat > /tmp/b3_$name.resc <<R
include @$P/MpptPlant.cs
logLevel 3
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "adc1: Analog.STM32_ADC @ sysbus 0x40012000 { IRQ -> nvic@18 }"
machine LoadPlatformDescriptionFromString "plant: Miscellaneous.MpptPlant @ sysbus 0x50000000"
sysbus.nvic Frequency 168000000
sysbus LoadELF @$B/zephyr/zephyr.elf
sysbus.usart2 CreateFileBackend @$O/uart_b3_$name.log true
sysbus.plant LogPath "$O/plant_b3_$name.log"
sysbus.plant Plan "$P/plans/$plan.plan"
emulation SetGlobalSerialExecution true
emulation RunFor "00:00:$secs"
sysbus.plant Finish
quit
R
  /usr/bin/time -o $O/time_b3_$name.txt -f "wall=%es user=%Us sys=%Ss maxrss=%MkB" timeout 900 \
    renode --disable-xwt --console --plain -e "include @/tmp/b3_$name.resc" < /dev/null > $O/renode_b3_$name.log 2>&1
  rc=$?
  echo "== B3 $name rc=$rc $(cat $O/time_b3_$name.txt) md5=$(md5sum < $O/plant_b3_$name.log 2>/dev/null | cut -c1-16) =="
  tail -2 $O/plant_b3_$name.log 2>/dev/null
  tail -2 $O/uart_b3_$name.log 2>/dev/null
  grep -aE "error CS|\[ERROR\]" $O/renode_b3_$name.log | head -5
}

run_row smoke d1 00.002000
if grep -q "INIT level" $O/plant_b3_smoke.log 2>/dev/null && grep -q "START duty" $O/plant_b3_smoke.log 2>/dev/null; then
  run_row d1a d1 60.020000
  run_row d1b d1 60.020000
  run_row d2 d2 60.020000
  run_row d3 d3 60.020000
else
  echo "SMOKE_FAIL"; head -20 $O/renode_b3_smoke.log
fi
echo "== DONE =="
