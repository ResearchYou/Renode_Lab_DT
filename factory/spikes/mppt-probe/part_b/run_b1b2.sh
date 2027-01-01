#!/bin/bash
# B1/B2 probe inside a pod: bash /work/p/run_b1b2.sh
set -u
O=/workspace/output; P=/work/p; mkdir -p $O
echo "== env =="
which renode west python3
renode --version 2>&1 | head -2
find /opt /root /usr/local /srv -name 'adc_stm32.c' 2>/dev/null | head -5 | tee $O/zephyr_paths.txt
ADC=$(find /opt /root /usr/local /srv -name 'adc_stm32.c' 2>/dev/null | head -1)
if [ -n "${ADC:-}" ]; then
  echo "ADC_SRC=$ADC" >> $O/zephyr_paths.txt
  grep -n -E "seq->channels|channels|dma|DMA|async|trigger|stm32_adc_start|SWSTART|ADON|continuous|CONT|IRQ_CONNECT|eoc|EOC" "$ADC" | head -120 > $O/adc_stm32_lines.txt
fi
RD=$(which renode); echo "renode=$RD" >> $O/zephyr_paths.txt
find /opt /usr -iname '*Renode.Peripherals*.dll' 2>/dev/null | head -5 >> $O/zephyr_paths.txt
DLL=$(find /opt /usr -iname '*Renode.Peripherals*.dll' 2>/dev/null | head -1)
if [ -n "${DLL:-}" ]; then
  strings "$DLL" 2>/dev/null | grep -E "FeedSample|STM32_ADC|Feed|Analog" | head -80 > $O/renode_adc_strings.txt
fi
ls /opt/renode 2>/dev/null | head -20 > $O/renode_ls.txt
find /opt/renode -name '*.dll' 2>/dev/null | head -10 >> $O/renode_ls.txt
for d in $(find /opt/renode -name '*.dll' 2>/dev/null | head -30); do
  if strings "$d" 2>/dev/null | grep -q "STM32_ADC"; then
    echo "DLL=$d" >> $O/renode_adc_strings.txt
    strings "$d" 2>/dev/null | grep -E "FeedSample|STM32_ADC|Continuous|ExternalTrigger|ConversionStarted|EOC" | head -60 >> $O/renode_adc_strings.txt
  fi
done
grep -n -E "adc_stm32_start_conversion|LL_ADC_REG_StartConversion|SetTrigger|EXTEN|EXTSEL|CONFIG_ADC_ASYNC|adc_context_start_sampling|LL_ADC_EnableIT|SetDMATransfer|DMA" "$ADC" 2>/dev/null | head -100 > $O/adc_stm32_trigger_lines.txt

build_run() {
  T=$1; RUNS=$2; RESC_EXTRA=$3; SECS=$4
  B=/tmp/adc$T
  EXTRA=""
  [ "$T" = "3" ] && EXTRA="-DCONF_FILE=/work/p/fw_adc/prj_no.conf"
  if ! west build -p always -b stm32f4_disco -d $B $P/fw_adc -- -DTEST=$T $EXTRA > $O/build_adc$T.log 2>&1; then
    echo "ADC TEST $T BUILD_FAIL"; grep -n "error:" $O/build_adc$T.log | head -5; return 1
  fi
  cat > /tmp/adc$T.resc <<R
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "adc1: Analog.STM32_ADC @ sysbus 0x40012000 { IRQ -> nvic@18 }"
sysbus.nvic Frequency 168000000
sysbus LoadELF @$B/zephyr/zephyr.elf
sysbus.usart2 CreateFileBackend @$O/uart_adc$T.log true
$RUNS
emulation RunFor "00:00:$SECS"
quit
R
  timeout 180 renode --disable-xwt --console --plain -e "include @/tmp/adc$T.resc" < /dev/null > $O/renode_adc$T.log 2>&1
  echo "== ADC TEST $T rc=$? =="
  head -30 $O/uart_adc$T.log 2>/dev/null
  grep -aE "error CS|\[ERROR\]" $O/renode_adc$T.log | head -5
}

# TEST 1 single channel, TEST 2 three channels in one sequence, TEST 3 poll+IRQ, 4 continuous, 5 external trigger
build_run 1 "sysbus.adc1 FeedSample 1234 1 100" "" 0.300000
build_run 2 "sysbus.adc1 FeedSample 1111 1 50
sysbus.adc1 FeedSample 2222 2 50
sysbus.adc1 FeedSample 3333 3 50" "" 0.300000
build_run 3 "sysbus.adc1 FeedSample 1234 1 10" "" 0.050000
build_run 4 "sysbus.adc1 FeedSample 1111 1 1
sysbus.adc1 FeedSample 2222 1 1
sysbus.adc1 FeedSample 3333 1 1" "" 0.050000
build_run 5 "sysbus.adc1 FeedSample 1500 1 10" "" 0.050000

# TEST 6: C# model feeds channel at CR2 SWSTART (Mode=1), single-channel firmware TEST 1
B=/tmp/adc6
if west build -p always -b stm32f4_disco -d $B $P/fw_adc -- -DTEST=1 > $O/build_adc6.log 2>&1; then
  cat > /tmp/adc6.resc <<R
include @$P/Probe.cs
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "adc1: Analog.STM32_ADC @ sysbus 0x40012000 { IRQ -> nvic@18 }"
machine LoadPlatformDescriptionFromString "probe: Miscellaneous.AdcProbe @ sysbus 0x50100000"
sysbus.nvic Frequency 168000000
sysbus LoadELF @$B/zephyr/zephyr.elf
sysbus.usart2 CreateFileBackend @$O/uart_adc6.log true
sysbus.probe LogPath "$O/probe_adc6.log"
sysbus.probe Mode 1
emulation RunFor "00:00:00.050000"
sysbus.probe Finish
quit
R
  timeout 120 renode --disable-xwt --console --plain -e "include @/tmp/adc6.resc" < /dev/null > $O/renode_adc6.log 2>&1
  echo "== ADC TEST 6 rc=$? =="
  cat $O/uart_adc6.log 2>/dev/null | head -10
  head -20 $O/probe_adc6.log 2>/dev/null
  grep -aE "error CS|\[ERROR\]" $O/renode_adc6.log | head -5
else
  echo "ADC TEST 6 BUILD_FAIL"; tail -10 $O/build_adc6.log
fi

# TEST 7: C# timer feeds every 50 us while firmware reads at 1 ms (Mode=2)
if [ -f $B/zephyr/zephyr.elf ]; then
  cat > /tmp/adc7.resc <<R
include @$P/Probe.cs
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "adc1: Analog.STM32_ADC @ sysbus 0x40012000 { IRQ -> nvic@18 }"
machine LoadPlatformDescriptionFromString "probe: Miscellaneous.AdcProbe @ sysbus 0x50100000"
sysbus.nvic Frequency 168000000
sysbus LoadELF @$B/zephyr/zephyr.elf
sysbus.usart2 CreateFileBackend @$O/uart_adc7.log true
sysbus.probe LogPath "$O/probe_adc7.log"
sysbus.probe Mode 2
emulation RunFor "00:00:00.050000"
sysbus.probe Finish
quit
R
  timeout 120 renode --disable-xwt --console --plain -e "include @/tmp/adc7.resc" < /dev/null > $O/renode_adc7.log 2>&1
  echo "== ADC TEST 7 rc=$? =="
  cat $O/uart_adc7.log 2>/dev/null | head -10
  head -10 $O/probe_adc7.log 2>/dev/null
  grep -aE "error CS|\[ERROR\]" $O/renode_adc7.log | head -5
fi

if [ "${SKIP_PWM:-0}" = "1" ]; then echo "== DONE =="; exit 0; fi
# B2 PWM: build, try overlay with pinctrl then without
PB=/tmp/pwm
if ! west build -p always -b stm32f4_disco -d $PB $P/fw_pwm > $O/build_pwm.log 2>&1; then
  echo "PWM build with pinctrl failed, retry without"
  sed -i '/pinctrl-/d' $P/fw_pwm/boards/stm32f4_disco.overlay
  west build -p always -b stm32f4_disco -d $PB $P/fw_pwm > $O/build_pwm2.log 2>&1 || { echo PWM_BUILD_FAIL; tail -20 $O/build_pwm2.log; }
fi
if [ -f $PB/zephyr/zephyr.elf ]; then
  for er in 0 1; do
    cat > /tmp/pwm$er.resc <<R
include @$P/Probe.cs
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "probe: Miscellaneous.PwmProbe @ sysbus 0x50100000"
sysbus.nvic Frequency 168000000
sysbus LoadELF @$PB/zephyr/zephyr.elf
sysbus.usart2 CreateFileBackend @$O/uart_pwm$er.log true
sysbus.probe LogPath "$O/probe_pwm$er.log"
sysbus.probe EnableRead $er
emulation SetGlobalSerialExecution true
emulation RunFor "00:00:01.500000"
sysbus.probe Finish
quit
R
    /usr/bin/time -o $O/time_pwm$er.txt -f "wall=%es user=%Us sys=%Ss" timeout 180 \
      renode --disable-xwt --console --plain -e "include @/tmp/pwm$er.resc" < /dev/null > $O/renode_pwm$er.log 2>&1
    echo "== PWM read=$er rc=$? $(cat $O/time_pwm$er.txt) =="
    head -25 $O/uart_pwm$er.log 2>/dev/null
    head -12 $O/probe_pwm$er.log 2>/dev/null
    tail -3 $O/probe_pwm$er.log 2>/dev/null
    grep -aE "error CS|\[ERROR\]" $O/renode_pwm$er.log | head -5
  done
fi
echo "== DONE =="
