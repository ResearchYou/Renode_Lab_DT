set -uo pipefail
W=/tmp/q; mkdir -p $W; cd /opt/zephyrproject/zephyr
west -q build -p always -b stm32f4_disco -d $W/b samples/sensor/accel_trig -- -DDTC_OVERLAY_FILE=/work/lis.overlay -DEXTRA_CONF_FILE=/work/extra.conf > $W/b.log 2>&1 || { grep -E 'error|warning' $W/b.log | head -20; exit 1; }
grep -c 'warning:' $W/b.log; grep -E '^CONFIG_(LIS2DW12|CORTEX_M_SYSTICK|SYS_CLOCK_HW_CYCLES_PER_SEC|LIS2DW12_TRIGGER)' $W/b/zephyr/.config
for case in "1 0.5 -0.25 1.0" "2 0 0 1"; do set -- $case
cat > $W/p.resc <<R
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
sysbus.nvic Frequency 168000000
include @/work/LIS2DW12Bus.cs
machine LoadPlatformDescriptionFromString "acc: Sensors.LIS2DW12Bus @ i2c1 0x19 { Interrupt1 -> gpioPortB@0 }"
sysbus LoadELF @$W/b/zephyr/zephyr.elf
sysbus.usart2 CreateFileBackend @$W/n0-$1.log true
emulation RunFor "0.3"
sysbus.i2c1.acc SampleRate
sysbus.i2c1.acc FeedAccelerationSample $2 $3 $4 400
emulation RunFor "2"
sysbus.i2c1.acc SampleRate
sysbus.i2c1.acc DrdyPulses
sysbus.i2c1.acc SampleRate
quit
R
s=$(date +%s.%N); timeout 600 renode --disable-xwt --console $W/p.resc > $W/r-$1.out 2>&1; e=$(date +%s.%N)
echo "== case $1 ($2,$3,$4) wall=$(awk -v a=$s -v b=$e 'BEGIN{printf "%.1f", b-a}') lines=$(wc -l < $W/n0-$1.log)"
head -4 $W/n0-$1.log; echo ...; tail -3 $W/n0-$1.log; echo "distinct values:"; sort $W/n0-$1.log | uniq -c | sort -rn | head -4
sed 's/\x1b\[[0-9;]*m//g' $W/r-$1.out | grep -v -E 'WARNING|^\s*$' | tail -12 | cut -c1-200
done
printf 'mach create\nmachine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl\nmachine LoadPlatformDescriptionFromString "acc: Sensors.LIS2DW12 @ i2c1 0x19 { Interrupt1 -> gpioPortB@0 }"\nsysbus.i2c1.acc\nquit\n' > $W/l.resc
timeout 120 renode --disable-xwt --console $W/l.resc 2>&1 | sed 's/\x1b\[[0-9;]*m//g' | sed -n '/methods are available/,/properties are available/p' | grep -E '^ - ' | head -40
