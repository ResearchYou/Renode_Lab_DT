#!/bin/bash
set -u
O=/workspace/output; P=/work/p; mkdir -p $O
head -10 /opt/renode/renode > $O/renode_script.txt 2>&1
west build -p always -b stm32f4_disco -d /tmp/b3d4 $P/fw_b3 -- -DB3_DBG=1 > $O/build_b3d4.log 2>&1 || { echo B3D4_BUILD_FAIL; tail -10 $O/build_b3d4.log; exit 1; }
runone() {
  name=$1; secs=$2; envpre=$3
  cat > /tmp/b3d4_$name.resc <<R
include @$P/MpptPlant.cs
logLevel 3
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "adc1: Analog.STM32_ADC @ sysbus 0x40012000 { IRQ -> nvic@18 }"
machine LoadPlatformDescriptionFromString "plant: Miscellaneous.MpptPlant @ sysbus 0x50000000"
sysbus.nvic Frequency 168000000
sysbus LoadELF @/tmp/b3d4/zephyr/zephyr.elf
sysbus.usart2 CreateFileBackend @$O/uart_b3d4_$name.log true
sysbus.plant LogPath "$O/plant_b3d4_$name.log"
sysbus.plant Plan "$P/plans/d1.plan"
emulation SetGlobalSerialExecution true
emulation RunFor "00:00:$secs"
sysbus.plant Finish
quit
R
  eval "$envpre /usr/bin/time -o $O/time_b3d4_$name.txt -v timeout 300 renode --disable-xwt --console --plain -e \"include @/tmp/b3d4_$name.resc\" < /dev/null > $O/renode_b3d4_$name.log 2>&1"
  rc=$?
  rss=$(grep -a "Maximum resident" $O/time_b3d4_$name.txt 2>/dev/null | awk '{print $NF}')
  el=$(grep -a "Elapsed (wall clock)" $O/time_b3d4_$name.txt 2>/dev/null | awk '{print $NF}')
  echo "== D4 $name rc=$rc elapsed=$el maxrss_kb=$rss =="
  head -12 $O/uart_b3d4_$name.log 2>/dev/null
  tail -2 $O/plant_b3d4_$name.log 2>/dev/null | cut -c1-180
}
runone a2 00:00:02.000000 "env"
runone b10 00:00:10.000000 "env"
runone c10 00:00:10.000000 "env MONO_GC_PARAMS=nursery-size=8m,soft-heap-limit=1200m"
runone d10 00:00:10.000000 "env MONO_GC_PARAMS=max-heap-size=1500m"
echo "== DONE =="
