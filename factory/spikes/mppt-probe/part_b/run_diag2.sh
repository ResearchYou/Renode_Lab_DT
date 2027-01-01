#!/bin/bash
set -u
O=/workspace/output; P=/work/p; mkdir -p $O
grep -n "struct adc_sequence" -A25 /opt/zephyrproject/zephyr/include/zephyr/drivers/adc.h > $O/adc_h.txt 2>&1
west build -p always -b stm32f4_disco -d /tmp/b3dbg $P/fw_b3 -- -DB3_DBG=1 > $O/build_b3dbg.log 2>&1 || { echo B3DBG_BUILD_FAIL; tail -10 $O/build_b3dbg.log; exit 1; }
cat > /tmp/b3dbg.resc <<R
include @$P/MpptPlant.cs
logLevel 3
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "adc1: Analog.STM32_ADC @ sysbus 0x40012000 { IRQ -> nvic@18 }"
machine LoadPlatformDescriptionFromString "plant: Miscellaneous.MpptPlant @ sysbus 0x50000000"
sysbus.nvic Frequency 168000000
sysbus LoadELF @/tmp/b3dbg/zephyr/zephyr.elf
sysbus.usart2 CreateFileBackend @$O/uart_dbg.log true
sysbus.plant LogPath "$O/plant_dbg.log"
sysbus.plant Plan "$P/plans/d1.plan"
emulation SetGlobalSerialExecution true
emulation RunFor "00:00:00.300000"
sysbus.plant Finish
quit
R
/usr/bin/time -o $O/time_dbg.txt -v timeout 120 renode --disable-xwt --console --plain -e "include @/tmp/b3dbg.resc" < /dev/null > $O/renode_dbg.log 2>&1
echo "== DBG rc=$? =="
head -40 $O/uart_dbg.log
grep -a "Maximum resident" $O/time_dbg.txt
tail -2 $O/plant_dbg.log
grep -a "error CS" $O/renode_dbg.log | head -3
# one 10s memory test with non-debug? same elf debug fine
echo "== DONE =="
