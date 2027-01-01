#!/bin/bash
set -u
O=/workspace/output; P=/work/p; mkdir -p $O
# B1 direct fixes T3/4/5 with channel setup
for T in 3 4 5; do
  B=/tmp/adcd$T
  west build -p always -b stm32f4_disco -d $B $P/fw_adc -- -DTEST=$T > $O/build_adcd$T.log 2>&1 || { echo "DIAG T$T BUILD_FAIL"; grep -n "error:" $O/build_adcd$T.log|head -3; continue; }
  cat > /tmp/adcd$T.resc <<R
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "adc1: Analog.STM32_ADC @ sysbus 0x40012000 { IRQ -> nvic@18 }"
sysbus.nvic Frequency 168000000
sysbus LoadELF @$B/zephyr/zephyr.elf
sysbus.usart2 CreateFileBackend @$O/uart_adcd$T.log true
R
  if [ "$T" = "3" ]; then echo "sysbus.adc1 FeedSample 1234 1 10" >> /tmp/adcd$T.resc
  elif [ "$T" = "4" ]; then printf 'sysbus.adc1 FeedSample 1111 1 1\nsysbus.adc1 FeedSample 2222 1 1\nsysbus.adc1 FeedSample 3333 1 1\n' >> /tmp/adcd$T.resc
  else echo "sysbus.adc1 FeedSample 1500 1 10" >> /tmp/adcd$T.resc; fi
  printf 'emulation RunFor "00:00:00.030000"\nquit\n' >> /tmp/adcd$T.resc
  timeout 120 renode --disable-xwt --console --plain -e "include @/tmp/adcd$T.resc" < /dev/null > $O/renode_adcd$T.log 2>&1
  echo "== DIAG ADC $T rc=$? =="
  head -20 $O/uart_adcd$T.log 2>/dev/null
  grep -aE "\[ERROR\]" $O/renode_adcd$T.log | head -2
done
# B3 build
B=/tmp/b3d
west build -p always -b stm32f4_disco -d $B $P/fw_b3 > $O/build_b3d.log 2>&1 || { echo B3D_BUILD_FAIL; tail -10 $O/build_b3d.log; exit 1; }
echo "B3D build ok"
for secs in 2 5 10 20; do
  name=s$secs
  cat > /tmp/b3d_$name.resc <<R
include @$P/MpptPlant.cs
logLevel 3
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "adc1: Analog.STM32_ADC @ sysbus 0x40012000 { IRQ -> nvic@18 }"
machine LoadPlatformDescriptionFromString "plant: Miscellaneous.MpptPlant @ sysbus 0x50000000"
sysbus.nvic Frequency 168000000
sysbus LoadELF @$B/zephyr/zephyr.elf
sysbus.usart2 CreateFileBackend @$O/uart_b3d_$name.log true
sysbus.plant LogPath "$O/plant_b3d_$name.log"
sysbus.plant Plan "$P/plans/d1.plan"
emulation SetGlobalSerialExecution true
emulation RunFor "00:00:$(printf '%02d' $((secs+1))).020000"
sysbus.plant Finish
quit
R
  /usr/bin/time -o $O/time_b3d_$name.txt -v timeout 400 renode --disable-xwt --console --plain -e "include @/tmp/b3d_$name.resc" < /dev/null > $O/renode_b3d_$name.log 2>&1
  rc=$?
  rss=$(grep -a "Maximum resident" $O/time_b3d_$name.txt 2>/dev/null | awk '{print $NF}')
  el=$(grep -a "Elapsed (wall clock)" $O/time_b3d_$name.txt 2>/dev/null | awk '{print $NF}')
  echo "== B3D $name rc=$rc elapsed=$el maxrss_kb=$rss =="
  tail -1 $O/plant_b3d_$name.log 2>/dev/null | cut -c1-160
  tail -1 $O/uart_b3d_$name.log 2>/dev/null
done
echo "== DONE =="
