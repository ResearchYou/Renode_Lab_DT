#!/bin/bash
set -u
O=/workspace/output; P=/work/p; mkdir -p $O
B=/tmp/b3f
west build -p always -b stm32f4_disco -d $B $P/fw_b3 -- -DB3_DBG=1 > $O/build_b3f.log 2>&1 || { echo B3F_BUILD_FAIL; tail -15 $O/build_b3f.log; exit 1; }
echo "B3F build ok"
run_row() {
  name=$1; plan=$2; dur=$3
  cat > /tmp/b3f_$name.resc <<R
include @$P/MpptPlant.cs
logLevel 3
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "adc1: Analog.STM32_ADC @ sysbus 0x40012000 { IRQ -> nvic@18 }"
machine LoadPlatformDescriptionFromString "plant: Miscellaneous.MpptPlant @ sysbus 0x50000000"
sysbus.nvic Frequency 168000000
sysbus LoadELF @$B/zephyr/zephyr.elf
sysbus.usart2 CreateFileBackend @$O/uart_b3f_$name.log true
sysbus.plant LogPath "$O/plant_b3f_$name.log"
sysbus.plant Plan "$P/plans/$plan.plan"
emulation SetGlobalSerialExecution true
emulation RunFor "$dur"
sysbus.plant Finish
quit
R
  /usr/bin/time -o $O/time_b3f_$name.txt -f "wall=%es user=%Us sys=%Ss maxrss=%MkB" timeout 700 \
    renode --disable-xwt --console --plain -e "include @/tmp/b3f_$name.resc" < /dev/null > $O/renode_b3f_$name.log 2>&1
  rc=$?
  echo "== B3F $name rc=$rc $(cat $O/time_b3f_$name.txt 2>/dev/null) md5=$(md5sum < $O/plant_b3f_$name.log 2>/dev/null | cut -c1-16) =="
  head -12 $O/uart_b3f_$name.log 2>/dev/null
  tail -2 $O/plant_b3f_$name.log 2>/dev/null | cut -c1-200
  grep -aE "error CS|\[ERROR\]" $O/renode_b3f_$name.log | head -3
}
run_row t2 d1 00:00:03.000000
run_row t10 d1 00:00:11.000000
rss=$(grep -o "maxrss=[0-9]*" $O/time_b3f_t10.txt 2>/dev/null | cut -d= -f2)
echo "t10 maxrss_kb=$rss"
if [ -n "${rss:-}" ] && [ "$rss" -lt 950000 ]; then
  run_row d1a d1 00:01:00.020000
  run_row d1b d1 00:01:00.020000
  run_row d2 d2 00:01:00.020000
  run_row d3 d3 00:01:00.020000
else
  echo "TOO_MUCH_MEMORY"
fi
echo "== DONE =="
