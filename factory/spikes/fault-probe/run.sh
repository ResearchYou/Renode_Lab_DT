#!/bin/bash
# StackWatch fault probe driver. Usage: bash run.sh main | q1 | q4 | q6 | q5 | overflow
set -u
O=/workspace/output
mkdir -p $O
P=/work/p
cd $P

build() { # name APP_MODE extra-conf-or-empty extra-defs
  local name="$1" mode="$2" conf="${3:-}" extra="${4:-}"
  rm -rf /tmp/b_$name
  local args=(-DAPP_MODE=$mode)
  [ -n "$conf" ] && args+=(-DEXTRA_CONF_FILE=$P/conf/$conf)
  [ -n "$extra" ] && args+=("$extra")
  if ! west build -p always -b stm32f4_disco -d /tmp/b_$name $P/app -- "${args[@]}" > $O/build_$name.log 2>&1; then
    echo "BUILD_FAIL $name"; tail -25 $O/build_$name.log; return 1
  fi
  cp /tmp/b_$name/zephyr/.config $O/config_$name.txt 2>/dev/null
  echo "BUILD_OK $name $(stat -c %s /tmp/b_$name/zephyr/zephyr.elf) bytes"
}

run_r() { # tag name resc timeout
  local tag="$1" name="$2" resc="$3" limit="${4:-60}" t0 t1 rc
  t0=$(date +%s.%N)
  timeout "$limit" renode --disable-xwt --console --plain -e "include @$resc" < /dev/null > $O/renode_$tag.log 2>&1
  rc=$?
  t1=$(date +%s.%N)
  echo "RENODE $tag rc=$rc wall=$(awk -v a=$t0 -v b=$t1 'BEGIN{printf "%.2f", b-a}')"
  return $rc
}

mk_fault_resc() { # file sel elf
  cat > "$1" <<EOF
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
sysbus.nvic Frequency 168000000
sysbus WriteDoubleWord 0x60000000 $2
macro reset "sysbus LoadELF @$3; sysbus.nvic Frequency 168000000"
runMacro \$reset
sysbus.usart2 CreateFileBackend @$O/uart_$4.log true
emulation RunFor "00:00:00.300000"
echo "PROBE end $4"
quit
EOF
}

do_q1q2() {
  build faults 1 || return 1
  local ELF=/tmp/b_faults/zephyr/zephyr.elf
  for kind in 1 2 3 4 5; do
    for raw in 0 1; do
      local sel=$kind; [ $raw = 1 ] && sel=$((10 + kind))
      local tag="q${kind}_${raw}"
      mk_fault_resc /tmp/r_$tag.resc $sel $ELF $tag
      run_r $tag n0 /tmp/r_$tag.resc 15
      echo "== UART $tag"; cat $O/uart_$tag.log 2>/dev/null
      echo "== RENODE $tag"
      grep -aE "FAULT|Fault|fault|Exception|exception|WARNING|ERROR|Unhandled|unhandled|halt|Halted|abort|Abort" $O/renode_$tag.log | grep -v "Loaded monitor\|Including script\|monitor commands" | head -8
    done
  done
}

do_q4() {
  build record 3 || return 1
  local ELF=/tmp/b_record/zephyr/zephyr.elf
  python3 - <<'PY'
open('/tmp/ram_20000000.bin','wb').write(bytes([0xA5])*(128*1024))
open('/tmp/ram_10000000.bin','wb').write(bytes([0xA5])*(64*1024))
PY
  for mode in fill nofill cpureset flash; do
    local tag="q4_$mode"
    local sel=0x3
    [ "$mode" = flash ] && sel=0x7
    local limit=15
    [ "$mode" = cpureset ] && limit=15
    [ "$mode" = flash ] && limit=25
    local reset_cmd='mach set "n0"
machine Reset'
    if [ "$mode" = fill ] || [ "$mode" = flash ]; then
      reset_cmd='mach set "n0"
machine Reset
sysbus LoadBinary @/tmp/ram_20000000.bin 0x20000000
sysbus LoadBinary @/tmp/ram_10000000.bin 0x10000000'
    elif [ "$mode" = cpureset ]; then
      reset_cmd='mach set "n0"
cpu Reset'
    fi
    cat > /tmp/r_$tag.resc <<EOF
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
sysbus.nvic Frequency 168000000
sysbus WriteDoubleWord 0x60000000 $sel
macro reset "sysbus LoadELF @$ELF; sysbus.nvic Frequency 168000000"
runMacro \$reset
sysbus.usart2 CreateFileBackend @$O/uart_$tag.log true
emulation RunFor "00:00:00.300000"
echo "PROBE pre-reset $tag"
$reset_cmd
emulation RunFor "00:00:00.020000"
echo "PROBE post-reset $tag"
python "import struct; from Antmicro.Renode.Core import EmulationManager; m=list(EmulationManager.Instance.CurrentEmulation.Machines)[0]; v=[int(m.SystemBus.ReadDoubleWord(0x60000100+4*i))&0xffffffff for i in range(8)]; open('$O/dump_$tag.bin','wb').write(struct.pack('<8I',*v)); open('$O/dump_$tag.txt','w').write(' '.join('%08x'%x for x in v))"
quit
EOF
    run_r $tag n0 /tmp/r_$tag.resc $limit
    echo "== UART $tag"; cat $O/uart_$tag.log 2>/dev/null
    echo "== DUMP $tag"; cat $O/dump_$tag.txt 2>/dev/null; ls -l $O/dump_$tag.bin 2>/dev/null
    echo "== RENODE $tag"; grep -aiE "error|exception|fault|invalid|python" $O/renode_$tag.log | grep -v "Loaded monitor\|Including script" | head -8
  done
}

dump_resc() { # out_log out_bin
  cat <<EOF
python "import struct; from Antmicro.Renode.Core import EmulationManager; m=list(EmulationManager.Instance.CurrentEmulation.Machines)[0]; v=[int(m.SystemBus.ReadDoubleWord(0x60000100+4*i))&0xffffffff for i in range(8)]; open('$2','wb').write(struct.pack('<8I',*v)); open('$1','w').write(' '.join('%08x'%x for x in v))"
EOF
}

do_q6() {
  [ -x /tmp/b_record/zephyr/zephyr.elf ] || build record 3 || return 1
  local ELF=/tmp/b_record/zephyr/zephyr.elf
  python3 - <<'PY'
open('/tmp/ram_20000000.bin','wb').write(bytes([0xA5])*(128*1024))
open('/tmp/ram_10000000.bin','wb').write(bytes([0xA5])*(64*1024))
PY
  for run in a b; do
    local tag="q6_$run"
    local f=/tmp/r_$tag.resc
    cat > $f <<EOF
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
sysbus.nvic Frequency 168000000
sysbus WriteDoubleWord 0x60000000 0x1
macro reset "sysbus LoadELF @$ELF; sysbus.nvic Frequency 168000000"
runMacro \$reset
sysbus.usart2 CreateFileBackend @$O/uart_$tag.log true
emulation RunFor "00:00:00.300000"
mach set "n0"
machine Reset
sysbus LoadBinary @/tmp/ram_20000000.bin 0x20000000
sysbus LoadBinary @/tmp/ram_10000000.bin 0x10000000
emulation RunFor "00:00:00.050000"
$(dump_resc $O/dump_${tag}_1.txt $O/dump_${tag}_1.bin)
emulation RunFor "00:00:00.150000"
mach set "n0"
machine Reset
sysbus LoadBinary @/tmp/ram_20000000.bin 0x20000000
sysbus LoadBinary @/tmp/ram_10000000.bin 0x10000000
emulation RunFor "00:00:00.050000"
$(dump_resc $O/dump_${tag}_2.txt $O/dump_${tag}_2.bin)
emulation RunFor "00:00:00.150000"
mach set "n0"
machine Reset
sysbus LoadBinary @/tmp/ram_20000000.bin 0x20000000
sysbus LoadBinary @/tmp/ram_10000000.bin 0x10000000
emulation RunFor "00:00:00.050000"
$(dump_resc $O/dump_${tag}_3.txt $O/dump_${tag}_3.bin)
quit
EOF
    run_r $tag n0 $f 120
    echo "== UART $tag"; cat $O/uart_$tag.log 2>/dev/null
  done
  for f in uart_q6 dump_q6_1 dump_q6_2 dump_q6_3; do
    local af="$O/${f}_a"; local bf="$O/${f}_b"
    case $f in
      uart_q6) af=$O/uart_q6_a.log; bf=$O/uart_q6_b.log;;
      dump_q6_1) af=$O/dump_q6_a_1.bin; bf=$O/dump_q6_b_1.bin;;
      dump_q6_2) af=$O/dump_q6_a_2.bin; bf=$O/dump_q6_b_2.bin;;
      dump_q6_3) af=$O/dump_q6_a_3.bin; bf=$O/dump_q6_b_3.bin;;
    esac
    if cmp -s "$af" "$bf"; then echo "CMP $f identical"; else echo "CMP $f DIFFER"; fi
  done
  echo "== DUMP q6 a"; sha256sum $O/dump_q6_a_*.bin 2>/dev/null; cat $O/dump_q6_a_1.txt $O/dump_q6_a_2.txt $O/dump_q6_a_3.txt 2>/dev/null
  echo "== RENODE q6a"; grep -aiE "error|exception|invalid|python" $O/renode_q6_a.log | grep -v "Loaded monitor\|Including script" | head -8
}

do_overflow() {
  for c in guard sentinel none; do
    local conf="$c.conf"; local tag="ovf_$c"
    build $tag 2 $conf || continue
    local ELF=/tmp/b_$tag/zephyr/zephyr.elf
    cat > /tmp/r_$tag.resc <<EOF
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
sysbus.nvic Frequency 168000000
macro reset "sysbus LoadELF @$ELF; sysbus.nvic Frequency 168000000"
runMacro \$reset
sysbus.usart2 CreateFileBackend @$O/uart_$tag.log true
emulation RunFor "00:00:01.500000"
echo "PROBE end $tag"
quit
EOF
    run_r $tag n0 /tmp/r_$tag.resc 30
    echo "== UART $tag"; tail -40 $O/uart_$tag.log 2>/dev/null
    echo "== RENODE $tag"; grep -aiE "fault|exception|error|warning|unhandled" $O/renode_$tag.log | grep -v "Loaded monitor\|Including script" | head -8
    if [ "$c" = guard ]; then
      local tag2="ovf_guard_raw"
      cat > /tmp/r_$tag2.resc <<EOF
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
sysbus.nvic Frequency 168000000
sysbus WriteDoubleWord 0x60000000 0x1
macro reset "sysbus LoadELF @$ELF; sysbus.nvic Frequency 168000000"
runMacro \$reset
sysbus.usart2 CreateFileBackend @$O/uart_$tag2.log true
emulation RunFor "00:00:00.600000"
quit
EOF
      run_r $tag2 n0 /tmp/r_$tag2.resc 30
      echo "== UART $tag2"; tail -10 $O/uart_$tag2.log 2>/dev/null
    fi
  done
  echo "== CONFIG ovf"; for c in guard sentinel none; do echo "$c: $(grep -E 'CONFIG_(ARM_MPU|MPU_STACK_GUARD|HW_STACK_PROTECTION|STACK_SENTINEL)=' $O/config_ovf_$c.txt 2>/dev/null | tr '\n' ' ')"; done
  cp /opt/renode/tests/unit-tests/mpu.robot $O/mpu.robot 2>/dev/null && echo "== MPU_ROBOT" && head -25 $O/mpu.robot
}

do_q5() {
  build inject 4 || return 1
  local ELF=/tmp/b_inject/zephyr/zephyr.elf
  local NM=$(command -v arm-zephyr-eabi-nm || true)
  [ -z "$NM" ] && NM=/opt/zephyr-sdk/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-nm
  echo "NM=$NM"
  $NM $ELF | grep -E "udf_table|fault_undef_label" > $O/nm_inject.txt 2>&1
  cat $O/nm_inject.txt
  local UDF=$($NM $ELF | awk '$3=="udf_table"{print $1}')
  echo "UDF_TABLE=0x$UDF"
  python3 - <<'PY2'
open('/tmp/ram_20000000.bin','wb').write(bytes([0xA5])*(128*1024))
open('/tmp/ram_10000000.bin','wb').write(bytes([0xA5])*(64*1024))
PY2
  local f=/tmp/r_q5.resc
  cat > $f <<EOF
include @$P/Injector.cs
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "inj: Miscellaneous.Injector @ sysbus 0x50000000"
sysbus.nvic Frequency 168000000
sysbus.inj LogPath "$O/model_q5.log"
sysbus WriteDoubleWord 0x60000010 0x$UDF
macro reset "sysbus LoadELF @$ELF; sysbus.nvic Frequency 168000000"
runMacro \$reset
sysbus.usart2 CreateFileBackend @$O/uart_q5.log true
EOF
  for i in 1 2 3 4 5; do
    cat >> $f <<EOF
emulation RunFor "00:00:00.200000"
mach set "n0"
machine Reset
sysbus LoadBinary @/tmp/ram_20000000.bin 0x20000000
sysbus LoadBinary @/tmp/ram_10000000.bin 0x10000000
EOF
  done
  cat >> $f <<EOF
emulation RunFor "00:00:00.200000"
quit
EOF
  run_r q5 n0 $f 60
  echo "== UART q5"; cat $O/uart_q5.log 2>/dev/null
  echo "== MODEL q5 file"; cat $O/model_q5.log 2>/dev/null
  echo "== MODEL q5 console"; grep -a "MODEL " $O/renode_q5.log 2>/dev/null
  echo "== RENODE q5"; grep -aiE "error|exception|invalid|python|injector" $O/renode_q5.log | grep -v "Loaded monitor\|Including script" | head -12
}

do_src() {
  cp /opt/zephyrproject/zephyr/drivers/flash/*stm32*.c $O/ 2>/dev/null
  ls /opt/zephyrproject/zephyr/drivers/flash/ > $O/flash_dir.txt 2>/dev/null
  grep -rn "STACK_SENTINEL\|z_check_stack_sentinel\|stack_sentinel" /opt/zephyrproject/zephyr/kernel /opt/zephyrproject/zephyr/arch/arm /opt/zephyrproject/zephyr/include > $O/sentinel_src.txt 2>/dev/null
  grep -rn "PG\|FLASH_CR\|flash_stm32_write" /opt/zephyrproject/zephyr/drivers/flash/*stm32*.c > $O/flash_pg.txt 2>/dev/null
  find /opt /usr -name "arm-zephyr-eabi-nm" 2>/dev/null > $O/nm_path.txt
  echo "SRC done"
}

case "${1:-main}" in
  main)
    echo "=== MAIN START $(date +%H:%M:%S)"
    do_q1q2
    do_q4
    do_q6
    do_overflow
    do_q5
    echo "=== MAIN DONE $(date +%H:%M:%S)"
    ;;
  main_small)
    echo "=== SMALL START $(date +%H:%M:%S)"
    do_q4
    do_overflow
    do_q5
    echo "=== SMALL DONE $(date +%H:%M:%S)"
    ;;
  q1) do_q1q2 ;;
  q4) do_q4 ;;
  q6) do_q6 ;;
  overflow) do_overflow ;;
  q5) do_q5 ;;
  src) do_src ;;
  *) echo "usage: run.sh main|main_small|q1|q4|q6|overflow|q5|src"; exit 2 ;;
esac