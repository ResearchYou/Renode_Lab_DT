#!/bin/bash
# Builds the probe firmware and runs three nodes with different crystals for 12 virtual seconds.
set -u
P=/work/p; O=/tmp/o; mkdir -p $O
echo "== time sources in the stock platform"
grep -nE '^[a-zA-Z0-9_]+: *(Timers|IRQControllers|Miscellaneous)\.' /opt/renode/platforms/cpus/stm32f4.repl
grep -nA3 -E '^(rtc|rcc|exti|timer2):' /opt/renode/platforms/cpus/stm32f4.repl
# Variant A: the timers, RTC and IWDG keep their objects (rcc refers to rtc) but leave the bus.
sed -E 's/^(timer[0-9]+|rtc|iwdg)(: Timers\.[A-Za-z0-9_]+ @ )sysbus 0x[0-9A-Fa-f]+/\1\2none/' \
  /opt/renode/platforms/cpus/stm32f4.repl > /tmp/o/cpu-none.repl
diff /opt/renode/platforms/cpus/stm32f4.repl /tmp/o/cpu-none.repl | grep -c '^>'
# Variant B: the stock file, then `sysbus Unregister`.
cp /opt/renode/platforms/cpus/stm32f4.repl /tmp/o/cpu-stock.repl
west build -p always -b stm32f4_disco -d /tmp/b $P/fw > /tmp/b.log 2>&1 || { tail -30 /tmp/b.log; exit 1; }
script() { # variant
  echo "include @$P/ClkProbe.cs"
  for i in 0 1 2; do
    ppb=(30000 -45000 7000); hz=(168002520 167996640 168008400)
    echo "mach create \"n$i\""
    if [ $1 = none ]; then echo "machine LoadPlatformDescription @/tmp/o/cpu-none.repl"; else
      echo "machine LoadPlatformDescription @/tmp/o/cpu-stock.repl"; fi
    if [ $1 = unreg ]; then
      for d in rtc iwdg timer1 timer2 timer3 timer4 timer5 timer6 timer7; do echo "sysbus Unregister sysbus.$d"; done; fi
    echo "machine LoadPlatformDescriptionFromString \"hub: Miscellaneous.ClkProbe @ sysbus 0x50000000 { IRQ -> nvic@62 }\""
    echo "sysbus.nvic Frequency ${hz[$i]}"
    echo "sysbus LoadELF @/tmp/b/zephyr/zephyr.elf"
    echo "sysbus.hub OscPpb ${ppb[$i]}"
    echo "sysbus.hub LogPath \"/tmp/o/$1/truth$i.csv\""
    echo "sysbus.usart2 CreateFileBackend @/tmp/o/$1/n$i.log true"
    echo "mach clear"
  done
  echo "emulation SetGlobalSerialExecution true"
  echo "emulation SetGlobalQuantum \"0.0001\""
  echo "emulation RunFor \"00:00:12.000000\""
  echo "quit"
}
for v in stock none unreg; do
  mkdir -p $O/$v; script $v > $O/$v.resc
  t0=$(date +%s.%N)
  timeout 150 renode --disable-xwt --console -e "include @/tmp/o/$v.resc" > /tmp/r-$v.log 2>&1 < /dev/null
  echo "===== $v rc=$? wall $(awk -v a=$t0 -v b=$(date +%s.%N) 'BEGIN{print b-a}')"
  grep -iE 'error|exception|could not' /tmp/r-$v.log | sort | uniq -c | head -5
  for i in 0 1 2; do echo "-- n$i"; head -3 $O/$v/n$i.log; tail -1 $O/$v/n$i.log; tail -1 $O/$v/truth$i.csv
    python3 -I -c "
r=[l.split(',') for l in open('$O/$v/truth$i.csv')]
e=[abs(int(x[1])) for x in r if int(x[0])>8_000_000_000]
print('samples',len(r),'max |err| ns after 8 s:',max(e) if e else None)"; done
done
echo "== crypto and drivers in Zephyr"; Z=${ZEPHYR_BASE:-/opt/zephyrproject/zephyr}; echo $Z
ls $Z/../modules/crypto 2>/dev/null; ls $Z/subsys/net/lib/ptp 2>/dev/null | head -3
