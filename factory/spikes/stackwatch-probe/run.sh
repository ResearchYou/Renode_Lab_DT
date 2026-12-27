#!/bin/bash
# sw01 probes P1 to P4. One build, one Renode run per mode, each with a wall timeout by pid (timeout(1)).
set -u
O=/workspace/output; mkdir -p $O
P=/work/p
west build -p always -b stm32f4_disco -d /tmp/b $P/app > $O/build.log 2>&1 || { echo BUILD_FAIL; tail -30 $O/build.log; exit 1; }
ELF=/tmp/b/zephyr/zephyr.elf
NM=$(command -v arm-zephyr-eabi-nm || find /opt -name arm-zephyr-eabi-nm | head -1)
OD=${NM%nm}objdump
UDF=$($NM $ELF | awk '$3=="udf_site"{print $1}')
$OD -d $ELF | awk '/<(do_panic|do_oops|udf_site)>:/{f=1} /^$/{f=0} f' | tee $O/sites.txt
python3 - <<'PY'
open('/tmp/fill20.bin','wb').write(b'\xa5'*(128*1024))
open('/tmp/fill10.bin','wb').write(b'\xa5'*(64*1024))
PY

run() { # tag mode runfor extra-monitor-lines
  local tag=$1 mode=$2 dur=$3 extra="${4:-}"
  [ "${PHASE:-}" = three ] && LIMIT=20
  cat > /tmp/r_$tag.resc <<R
include @$P/ProbeBench.cs
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "bench: Miscellaneous.ProbeBench @ sysbus 0x50000000 { IRQ -> nvic@62 }"
sysbus.nvic Frequency 168000000
sysbus.bench LogPath "$O/bench_$tag.log"
sysbus.bench Mode $mode
sysbus.bench Ptr $(printf '0x%x' $((0x$UDF | 1)))
$extra
macro reset "sysbus LoadELF @$ELF; sysbus.nvic Frequency 168000000; sysbus LoadBinary @/tmp/fill20.bin 0x20000000; sysbus LoadBinary @/tmp/fill10.bin 0x10000000"
macro first "sysbus LoadELF @$ELF; sysbus.nvic Frequency 168000000"
runMacro \$first
sysbus.usart2 CreateFileBackend @$O/uart_$tag.log true
emulation RunFor "$dur"
quit
R
  /usr/bin/time -o $O/time_$tag.txt -f "wall=%es maxrss=%MkB" timeout ${LIMIT:-90} renode --disable-xwt --console --plain -e "include @/tmp/r_$tag.resc" < /dev/null > $O/renode_$tag.log 2>&1
  echo "== $tag rc=$? $(tail -1 $O/time_$tag.txt)"
  cat $O/uart_$tag.log 2>/dev/null | grep -a "BOOT\|FAULT"
  grep -v "^$" $O/bench_$tag.log 2>/dev/null | head -${5:-60}
  grep -aE "\[ERROR\]|\[WARNING\].*(eset|abort|nvic)|error CS" $O/renode_$tag.log | head -5
}

case ${1:-all} in
all)
  run panic 1 0.05
  run oops 2 0.05
  run isr 3 0.05 "sysbus.bench IrqAtUs 15000"
  run thread 4 0.05
  run double 5 0.05
  run cut 7 0.05 "sysbus.bench CutAfter 5"
  run reboot 9 0.05
  run resets 10 0.14 'sysbus.bench ResetTimes "20000,40000,60000,80000,100000"' 200
  run resets_b 10 0.14 'sysbus.bench ResetTimes "20000,40000,60000,80000,100000"' 0
  cmp $O/bench_resets.log $O/bench_resets_b.log && echo "CMP resets identical" || echo "CMP resets DIFFER"
  run ovfA 11 0.05
  run ovfB 12 0.05
  run ovfC 13 0.05
  ;;
two)
  run panic_in_h 6 0.05 'sysbus.bench ResetTimes "30000"'
  run udf_in_h 5 0.05 'sysbus.bench ResetTimes "30000"'
  run slow 14 0.05 "sysbus.bench ProgramUs 500"
  run slowcut 14 0.05 $'sysbus.bench ProgramUs 500\nsysbus.bench CutAfter 3'
  run stuck 15 0.05
  run ovfA 11 0.05
  run ovfB 12 0.05
  run ovfC 13 0.05
  run long 16 8.1 'sysbus.bench ResetTimes "900000,1800000,2700000,3600000,4500000,5400000,6300000,7200000"' 30
  ;;
three)
  PHASE=three
  for cfg in guard sentinel; do
    if [ $cfg = sentinel ]; then
      printf 'CONFIG_ARM_MPU=n\nCONFIG_HW_STACK_PROTECTION=n\nCONFIG_MPU_STACK_GUARD=n\nCONFIG_STACK_SENTINEL=y\n' > /tmp/sent.conf
      west build -p always -b stm32f4_disco -d /tmp/bs $P/app -- -DEXTRA_CONF_FILE=/tmp/sent.conf > $O/build_s.log 2>&1 || { echo BUILD_FAIL; tail -20 $O/build_s.log; exit 1; }
      ELF=/tmp/bs/zephyr/zephyr.elf; UDF=$($NM $ELF | awk '$3=="udf_site"{print $1}')
    fi
    for m in 21 22 23 31 32 33; do
      run ${cfg}_$m $m 0.1
      grep "MARK \(1\|2\|6\|7\|19\|20\) " $O/bench_${cfg}_$m.log
      grep -a "FAULT\|MMFAR\|Stacking\|Violation\|r0/a1\|reason" $O/uart_${cfg}_$m.log | head -8
    done
  done
  ;;
esac
