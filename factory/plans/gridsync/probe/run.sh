#!/bin/bash
# GridSync first-spike pod: builds probe/fw and runs three nodes for 85 virtual seconds
# on seed $SEED. Writes truth-<n>.csv, msg-<n>.log and wall_seconds.txt to /workspace/output.
set -u
SEED=${SEED:-1}
P=/work
O=/workspace/output/s${SEED}
mkdir -p "$O" /tmp/o
echo "== seed $SEED =="
# Platform without exact-time timers/RTC/IWDG (they stay as objects for rcc).
sed -E 's/^(timer[0-9]+|rtc|iwdg)(: Timers\.[A-Za-z0-9_]+ @ )sysbus 0x[0-9A-Fa-f]+/\1\2none/' \
  /opt/renode/platforms/cpus/stm32f4.repl > /tmp/o/cpu-none.repl
echo "platform lines changed: $(diff /opt/renode/platforms/cpus/stm32f4.repl /tmp/o/cpu-none.repl | grep -c '^>')"
t0=$(date +%s.%N)
west build -p always -b stm32f4_disco -d /tmp/b $P/fw > /tmp/b.log 2>&1 || { tail -40 /tmp/b.log; exit 1; }
t1=$(date +%s.%N)
echo "build wall $(awk -v a=$t0 -v b=$t1 'BEGIN{printf "%.1f", b-a}')"
python3 - "$SEED" > /tmp/o/s${SEED}.resc <<'PY'
import sys
sys.path.insert(0, "/work")
import plan
seed = int(sys.argv[1])
print('include @/work/ClkProbe.cs')
ids = ("primary", "backup")
for i in range(3):
    pl = plan.Plan(seed, i)
    print('mach create "n%d"' % i)
    print('machine LoadPlatformDescription @/tmp/o/cpu-none.repl')
    print('machine LoadPlatformDescriptionFromString "hub: Miscellaneous.ClkProbe @ sysbus 0x50000000 { IRQ -> nvic@62 }"')
    print('sysbus.nvic Frequency %d' % pl.nvic_hz)
    print('sysbus LoadELF @/tmp/b/zephyr/zephyr.elf')
    print('sysbus.hub Seed %d' % seed)
    print('sysbus.hub Node %d' % i)
    print('sysbus.hub OutDir "/workspace/output/s%d"' % seed)
    print('sysbus.usart2 CreateFileBackend @/tmp/o/n%d.log true' % i)
    print('mach clear')
print('emulation SetGlobalSerialExecution true')
print('emulation SetGlobalQuantum "0.0005"')
print('emulation RunFor "00:01:25.000000"')
print('quit')
PY
r0=$(date +%s.%N)
timeout 300 renode --disable-xwt --console -e "include @/tmp/o/s${SEED}.resc" > "$O/renode.log" 2>&1 < /dev/null
rc=$?
r1=$(date +%s.%N)
wall=$(awk -v a=$r0 -v b=$r1 'BEGIN{printf "%.3f", b-a}')
echo "$wall" > "$O/wall_seconds.txt"
echo "RENODE seed=$SEED rc=$rc wall_seconds=$wall"
grep -iE 'error|exception|could not' "$O/renode.log" | sort | uniq -c | head -10
for i in 0 1 2; do
  echo "-- node $i: $(head -1 $O/msg-$i.log | cut -c1-120) ... $(tail -1 $O/truth-$i.csv 2>/dev/null)"
done
exit $rc
