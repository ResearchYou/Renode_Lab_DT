#!/bin/bash
# Inspection run: copy Zephyr fault sources and dump Renode MPU/CPU interfaces.
set -u
O=/workspace/output
mkdir -p $O
Z=$(west topdir 2>/dev/null || true)
echo "ZEPHYR_BASE=$ZEPHYR_BASE west_top=$Z"
find / -path "*cortex_m/fault.c" -o -path "*zephyr/fatal.h" 2>/dev/null > $O/found.txt
cat $O/found.txt
for f in $(cat $O/found.txt); do
  cp "$f" "$O/$(echo "$f" | tr '/' '_')"
done
for pat in "CONFIG_FAULT_DUMP" "EXTRA_EXCEPTION_INFO" "STACK_SENTINEL" "MPU_STACK_GUARD" "HW_STACK_PROTECTION"; do
  echo "=== $pat"
  grep -rn -A12 "config ${pat#CONFIG_}" /opt 2>/dev/null | head -40
done > $O/kconfig.txt
# search for arch_esf definition
grep -rln "struct arch_esf" / 2>/dev/null | head -20 > $O/esf.txt
cat $O/esf.txt
for f in $(cat $O/esf.txt); do
  cp "$f" "$O/esf_$(echo "$f" | tr '/' '_')"
done
# Renode: platform lines for MPU/MRAM and assembly names
cp /opt/renode/platforms/cpus/stm32f4.repl $O/stm32f4.repl 2>/dev/null
cp /opt/renode/platforms/boards/stm32f4_discovery-kit.repl $O/board.repl 2>/dev/null
grep -nEi "mpu|0x60000000|mram|hostfs|flash" $O/stm32f4.repl $O/board.repl > $O/repl_lines.txt 2>/dev/null
find /opt/renode -iname "*mpu*" > $O/renode_mpu_files.txt 2>/dev/null
ls /opt/renode > $O/renode_ls.txt
cat > $O/mpu.resc <<'EOF'
include @/work/p/DumpMpu.cs
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
sysbus.nvic Frequency 168000000
sysbus LoadPlatformDescriptionFromString "dump: Miscellaneous.DumpMpu @ sysbus 0x50000000"
emulation RunFor "00:00:00.050000"
quit
EOF
timeout 120 renode --disable-xwt --console --plain -e "include @$O/mpu.resc" > $O/renode_mpu.log 2>&1 < /dev/null
echo "renode rc=$?"
echo "== dump"; head -100 $O/renode_mpu.log
echo "== kconfig"; cat $O/kconfig.txt
echo "== repl"; cat $O/repl_lines.txt
echo "== files"; cat $O/renode_mpu_files.txt