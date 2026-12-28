#!/bin/bash
# mt01 Q3 cost, inside a pod: bash /work/p/cost.sh   5 virtual s of a 5 kHz loop, three ways.
set -u
O=/workspace/output; P=/work/p; mkdir -p $O
for m in 1 2 3; do
  west build -p always -b stm32f4_disco -d /tmp/b$m $P -- -DLOOP=$m > $O/build$m.log 2>&1 || { echo BUILD_FAIL; tail -30 $O/build$m.log; exit 1; }
  cat > /tmp/a$m.resc <<R
include @$P/MotorPlant.cs
logLevel 3
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "adc1: Analog.STM32_ADC @ sysbus 0x40012000 { IRQ -> nvic@18 }"
machine LoadPlatformDescriptionFromString "plant: Miscellaneous.MotorPlant @ sysbus 0x50000000"
sysbus.nvic Frequency 168000000
sysbus LoadELF @/tmp/b$m/zephyr/zephyr.elf
sysbus.usart2 CreateFileBackend @$O/uart$m.log true
sysbus.adc1 FeedSample 1234 1 30000
emulation RunFor "00:00:05.100000"
quit
R
  /usr/bin/time -o $O/time$m.txt -f "wall=%es user=%Us sys=%Ss maxrss=%MkB" timeout 300 \
    renode --disable-xwt --console --plain -e "include @/tmp/a$m.resc" < /dev/null > $O/renode$m.log 2>&1
  echo "== LOOP=$m rc=$? $(tail -1 $O/time$m.txt)"; grep ADC $O/uart$m.log
  grep -a -E "error CS|\[ERROR\]" $O/renode$m.log | head -3
done
