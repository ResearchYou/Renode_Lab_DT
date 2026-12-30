#!/bin/bash
# MPU/userspace probe, one pod. Builds the calibration (stackwatch guard_31), userspace
# (Q1-Q4) and manual-MPU (Q5) variants; stops if the calibration differs. Every case is run
# twice and the two bench logs are compared. Evidence goes to /workspace/output.
set -u
O=/workspace/output; mkdir -p $O; P=/work/p; Z=${ZEPHYR_BASE:-/opt/zephyrproject/zephyr}

build() { # tag [extra-conf]
  local x=""; [ -n "${2:-}" ] && x="-- -DEXTRA_CONF_FILE=$2"
  west build -p always -b stm32f4_disco -d /tmp/b_$1 $P/app $x > $O/build_$1.log 2>&1
  local rc=$?
  echo "== build $1 rc=$rc $(grep -aE 'FLASH:|RAM:' $O/build_$1.log | tr '\n' ' ')"
  [ $rc = 0 ] || { tail -30 $O/build_$1.log; exit 1; }
  cp /tmp/b_$1/zephyr/zephyr.elf $O/$1.elf; cp /tmp/b_$1/zephyr/zephyr.map $O/$1.map
  cp /tmp/b_$1/zephyr/.config $O/$1.config
}

run() { # tag build mode virtual-seconds
  local t=$1
  cat > /tmp/r_$t.resc <<R
include @$P/MpuBench.cs
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "bench: Miscellaneous.MpuBench @ sysbus 0x50000000 "
sysbus.nvic Frequency 168000000
sysbus.bench LogPath "$O/bench_$t.log"
sysbus.bench Mode $3
macro first "sysbus LoadELF @/tmp/b_$2/zephyr/zephyr.elf; sysbus.nvic Frequency 168000000"
runMacro \$first
sysbus.usart2 CreateFileBackend @$O/uart_$t.log true
emulation RunFor "$4"
quit
R
  /usr/bin/time -o $O/time_$t.txt -f "wall=%es user=%Us sys=%Ss maxrss=%MkB" \
    timeout 300 renode --disable-xwt --console --plain -e "include @/tmp/r_$t.resc" \
    < /dev/null > $O/renode_$t.log 2>&1
  local rc=$?
  echo "== $t rc=$rc $(tail -1 $O/time_$t.txt)"
}

pair() { # name build mode virtual-seconds
  run ${1}_a $2 $3 $4
  run ${1}_b $2 $3 $4
  if cmp -s $O/bench_${1}_a.log $O/bench_${1}_b.log; then r=identical; else r=DIFFER; fi
  echo "CMP $1 $r" | tee -a $O/cmp.txt
}

build cal
run cal cal 31 0.12
grep -aq "MARK 1 00000013" $O/bench_cal.log || { echo CALIB_FAIL; cat $O/bench_cal.log; exit 1; }
echo "CALIB OK: $(grep -a 'MARK 1 ' $O/bench_cal.log | head -1)"
build usr $P/app/user.conf
build q5 $P/app/q5.conf

pair Q1 usr 1 0.3
pair tables usr 2 4.0
pair Q4 usr 400 10.0
pair Q5 q5 600 1.5
for v in 1 2 3; do pair Q5wrong$v q5 $((600 + v)) 0.1; done

echo "--- Q1"; grep -aE 'RC |Q1 |FAULT|BOOT' $O/uart_Q1_a.log
echo "--- MPU at first fault (tables)"; grep -a '^MPU' $O/uart_tables_a.log | head -9; grep -a '^STACK' $O/uart_tables_a.log
for n in tables Q5 Q5wrong1 Q5wrong2 Q5wrong3; do
  echo "--- $n"; grep -a ' CASE\|DONE' $O/bench_${n}_a.log
  grep -a 'did not end\|^RC \|^FAULT' $O/uart_${n}_a.log | head -5
done
echo "--- Q4"
grep -a 'Q4 ran' $O/uart_Q4_a.log; grep -a 'MARK 3\|DONE' $O/bench_Q4_a.log
python3 - $O/bench_Q4_a.log <<'PY'
import sys
L = [l.split() for l in open(sys.argv[1])]
p = [int(l[0]) for l in L if l[1:2] == ["PUMP"]]
g = [int(l[0]) for l in L if l[1:2] == ["PLUGIN"]]
d = max((b - a, a) for a, b in zip(p, p[1:]))
print(f"pulses={len(p)} longest_gap_us={d[0]} at_us={d[1]} plugin_starts={len(g)} last_start_us={g[-1]}")
PY
echo ALL_DONE
