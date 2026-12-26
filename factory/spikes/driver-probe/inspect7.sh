#!/bin/bash
set -u
out=/workspace/output
mkdir -p "$out"
{
  echo "== tools"
  for x in monodis ikdasm ilspycmd dotnet mono csharp; do which $x 2>/dev/null; done
  echo "== renode dir dlls"
  ls /opt/renode/*.dll 2>/dev/null | head
  ls /opt/renode | grep -i dll | head
  echo "== tests mentioning STM32F4_I2C or i2c"
  grep -rn -i "STM32F4_I2C\|I2C.STM32" /opt/renode/tests /opt/renode/scripts 2>/dev/null | head -30
  echo "== zephyr samples using i2c_write_read on stm32"
  grep -rn "i2c_write_read\|i2c_burst_read" /opt/zephyrproject/zephyr/tests/drivers/i2c 2>/dev/null | head -20
  echo "== stm32 i2c test dts overlays / prj"
  ls /opt/zephyrproject/zephyr/tests/drivers/i2c/ 2>/dev/null | head -20
  echo "== renode I2C tests"
  ls /opt/renode/tests/peripherals/ 2>/dev/null | grep -i -E "i2c|stm32" | head -20
  grep -rln "I2C" /opt/renode/tests/platforms 2>/dev/null | head -20
} > "$out/inspect7.txt" 2>&1
cat > /tmp/dump4.resc <<'EOF'
include @/work/p/Dump4.cs
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "dump4: Miscellaneous.Dump4 @ sysbus 0x50000000"
quit
EOF
timeout 120 renode --disable-xwt --console -e "include @/tmp/dump4.resc" > "$out/dump4.log" 2>&1 < /dev/null
echo done > "$out/done.txt"