#!/bin/bash
# Source and interface inspection inside the base image (no firmware build).
set -u
mkdir -p /workspace/output
out=/workspace/output
{
  echo "== renode bin"
  which renode
  readlink -f "$(which renode)"
  renode --version 2>&1 | head -3
  echo "== find sources/platforms"
  find / \( -name "STM32F4_I2C*" -o -name "II2CPeripheral*" -o -name "ISPIPeripheral*" -o -name "stm32f4*.repl" -o -name "stm32f4*.cs" \) 2>/dev/null | head -60
  echo "== renode dir listing"
  rdir=$(dirname "$(readlink -f "$(which renode)")")
  echo "RDIR=$rdir"
  ls "$rdir" | head -60
  echo "== cs files near renode"
  find "$rdir" -name "*.cs" 2>/dev/null | head -40
  echo "== strings I2C interfaces in dlls"
  for d in "$rdir"/Antmicro.Renode.Peripherals*.dll; do
    echo "-- $d"
    strings "$d" | grep -E "II2CPeripheral|ISPIPeripheral|I2CPeripheral|FinishTransmission|STM32F4_I2C|STM32F4_SPI" | sort -u | head -30
  done
  echo "== renode platform repl i2c/spi lines"
  find / -name "stm32f4_discovery-kit.repl" -o -name "stm32f4.repl" -o -name "stm32f4_disco*.dts*" 2>/dev/null | head -20
  echo "== zephyr board dts"
  find / -path "*boards/st/stm32f4_disco*" 2>/dev/null | head -20
} > "$out/inspect_files.txt" 2>&1
for f in $(find / -name "stm32f4_discovery-kit.repl" -o -name "stm32f4.repl" 2>/dev/null | head -4); do
  echo "==== $f" >> "$out/inspect_files.txt"
  grep -n -i -E "i2c|spi|gpio" "$f" | head -80 >> "$out/inspect_files.txt"
done
for f in $(find / -path "*boards/st/stm32f4_disco*" -type f 2>/dev/null | head -40); do
  echo "==== $f" >> "$out/inspect_files.txt"
  cat "$f" >> "$out/inspect_files.txt"
done
cat > /tmp/dump.resc <<'EOF'
include @/work/p/Dump.cs
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "dump: Miscellaneous.Dump @ sysbus 0x50000000"
quit
EOF
timeout 120 renode --disable-xwt --console -e "include @/tmp/dump.resc" > "$out/dump_renode.log" 2>&1 < /dev/null
echo "RC=$?" >> "$out/dump_renode.log"
cp /tmp/dump.resc "$out/" 2>/dev/null
ls -la "$out"