#!/bin/bash
set -u
O=/workspace/output; P=/work/p; mkdir -p $O
for T in 3 4 5 8; do
  B=/tmp/adcf$T
  west build -p always -b stm32f4_disco -d $B $P/fw_adc -- -DTEST=$T > $O/build_adcf$T.log 2>&1 || { echo "FIX TEST $T BUILD_FAIL"; grep -n "error:" $O/build_adcf$T.log | head -5; continue; }
  cat > /tmp/adcf$T.resc <<R
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "adc1: Analog.STM32_ADC @ sysbus 0x40012000 { IRQ -> nvic@18 }"
sysbus.nvic Frequency 168000000
sysbus LoadELF @$B/zephyr/zephyr.elf
sysbus.usart2 CreateFileBackend @$O/uart_adcf$T.log true
R
  if [ "$T" = "3" ]; then
    echo "sysbus.adc1 FeedSample 1234 1 10" >> /tmp/adcf$T.resc
  elif [ "$T" = "4" ]; then
    echo "sysbus.adc1 FeedSample 1111 1 1" >> /tmp/adcf$T.resc
    echo "sysbus.adc1 FeedSample 2222 1 1" >> /tmp/adcf$T.resc
    echo "sysbus.adc1 FeedSample 3333 1 1" >> /tmp/adcf$T.resc
  elif [ "$T" = "5" ]; then
    echo "sysbus.adc1 FeedSample 1500 1 10" >> /tmp/adcf$T.resc
  else
    echo "sysbus.adc1 FeedSample 1700 1 10" >> /tmp/adcf$T.resc
  fi
  cat >> /tmp/adcf$T.resc <<R
emulation RunFor "00:00:00.030000"
quit
R
  timeout 120 renode --disable-xwt --console --plain -e "include @/tmp/adcf$T.resc" < /dev/null > $O/renode_adcf$T.log 2>&1
  echo "== ADC FIX $T rc=$? =="
  cat $O/uart_adcf$T.log 2>/dev/null | head -20
  grep -aE "error CS|\[ERROR\]" $O/renode_adcf$T.log | head -3
done
grep -n -E "SetTriggerSource|StartConversion|EXTEN|TRIG_SOFTWARE|dma|ASYNC" /opt/zephyrproject/zephyr/drivers/adc/adc_stm32.c | head -80 > $O/adc_trigger2.txt
sed -n "1240,1440p" /opt/zephyrproject/zephyr/drivers/adc/adc_stm32.c > $O/adc_irqcode.txt
sed -n "450,500p;1930,2020p" /opt/zephyrproject/zephyr/drivers/adc/adc_stm32.c > $O/adc_trigcode.txt
