set -uo pipefail
# Run with --firmware factory/spikes/quakenet/probe --firmware-path /work --cmd "bash /work/resd/run.sh"
W=/tmp/q; mkdir -p $W; cd /opt/zephyrproject/zephyr
west -q build -p always -b stm32f4_disco -d $W/b samples/sensor/accel_trig -- -DDTC_OVERLAY_FILE=/work/lis.overlay -DEXTRA_CONF_FILE=/work/extra.conf > $W/b.log 2>&1 || { tail -20 $W/b.log; exit 1; }
cd $W
python3 /work/resd/mk.py $W/p.csv $W/plan.resd

python3 /opt/renode/tools/csv2resd/csv2resd.py --input $W/p.csv --frequency 100 --start-time 0 --map acceleration:x,y,z:x,y,z $W/c2r.resd 2>&1 | tail -3
ls -l $W/*.resd; cmp $W/plan.resd $W/c2r.resd && echo "RESD-BYTES-IDENTICAL"; od -A d -t x1 $W/c2r.resd | head -5; od -A d -t x1 $W/plan.resd | head -5
run_case() { # name, feed-line, when(before|after)
cat > $W/$1.resc <<R
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
sysbus.nvic Frequency 168000000
include @/work/LIS2DW12Bus.cs
machine LoadPlatformDescriptionFromString "acc: Sensors.LIS2DW12Bus @ i2c1 0x19 { Interrupt1 -> gpioPortB@0 }"
sysbus LoadELF @$W/b/zephyr/zephyr.elf
sysbus.usart2 CreateFileBackend @$W/$1.log true
R
if [ "$3" = before ]; then echo "$2" >> $W/$1.resc; fi
cat >> $W/$1.resc <<R
emulation RunFor "0.3"
sysbus.i2c1.acc SampleRate
R
if [ "$3" = after ]; then echo "$2" >> $W/$1.resc; fi
cat >> $W/$1.resc <<R
emulation RunFor "3"
sysbus.i2c1.acc SampleRate
sysbus.i2c1.acc DrdyPulses
sysbus.i2c1.acc ResdApplied
sysbus.i2c1.acc ResdLastIndex
sysbus.i2c1.acc TickNs
quit
R
timeout 300 renode --disable-xwt --console $W/$1.resc > $W/$1.out 2>&1
echo "== case $1 rc=$? lines=$(wc -l < $W/$1.log)"
sed 's/\x1b\[[0-9;]*m//g' $W/$1.out | grep -v -E '^\s*$|Renode, version' | grep -E -i 'error|exception|^[0-9]+$|warn' | head -8 | cut -c1-220
grep -n accel $W/$1.log | sed -n '1,3p;28,34p;100,102p;250,252p;295,300p'; echo ...; tail -2 $W/$1.log
}
run_case play_before "sysbus.i2c1.acc PlayResd @$W/c2r.resd" before
run_case prop_after "sysbus.i2c1.acc AccelerationX 0.5" after



