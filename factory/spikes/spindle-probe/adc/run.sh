#!/bin/bash
# mt01 Q3, inside a pod: bash /work/p/run.sh   (firmware dir = adc/)
set -u
O=/workspace/output; P=/work/p; mkdir -p $O
west build -p always -b stm32f4_disco -d /tmp/b $P > $O/build.log 2>&1 || { echo BUILD_FAIL; tail -30 $O/build.log; exit 1; }
cat > /tmp/a.resc <<R
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "adc1: Analog.STM32_ADC @ sysbus 0x40012000 { IRQ -> nvic@18 }"
sysbus.nvic Frequency 168000000
sysbus LoadELF @/tmp/b/zephyr/zephyr.elf
sysbus.usart2 CreateFileBackend @$O/uart.log true
emulation RunFor "00:00:00.015000"
sysbus.adc1 FeedSample 1234 1 3
emulation RunFor "00:00:00.030000"
sysbus.adc1 FeedSample 2000 1 3
emulation RunFor "00:00:00.080000"
quit
R
timeout 120 renode --disable-xwt --console --plain -e "include @/tmp/a.resc" < /dev/null > $O/renode.log 2>&1
echo "rc=$?"
cat $O/uart.log
grep -a -E "ERROR|WARNING|adc" $O/renode.log | cut -c1-200 | head -20
