#!/bin/bash
set -u
out=/workspace/output
mkdir -p "$out/zephyr"
cp /opt/zephyrproject/zephyr/drivers/spi/spi_stm32.c /opt/zephyrproject/zephyr/drivers/spi/spi_stm32.h "$out/zephyr/" 2>/dev/null
cp /opt/zephyrproject/zephyr/drivers/spi/spi_context.h "$out/zephyr/" 2>/dev/null
{
  echo "== SPI CS examples in tests"
  grep -rn -i -E "cs *->|-> *gpio|FinishTransmission|SPI\.[A-Za-z0-9_]+ @" /opt/renode/tests/platforms /opt/renode/platforms/boards 2>/dev/null | grep -i -E "spi|cs|flash" | head -60
  echo "== zephyr spi driver CS / SPE handling"
  grep -n -E "cs_control|SPI_CR1_SPE|LL_SPI_Enable|LL_SPI_Disable|CS_ACTIVE|CS_INACTIVE|Finish|gpio_pin" /opt/zephyrproject/zephyr/drivers/spi/spi_stm32.c | head -80
  echo "== renode tests spi"
  grep -rn -E "spi[0-9]|CS" /opt/renode/tests/platforms/NRF52840.robot /opt/renode/tests/platforms/STM32L072.robot 2>/dev/null | head -30
  echo "== renode test perf SPI patterns"
  grep -rln "SPI\." /opt/renode/tests/platforms | head
} > "$out/inspect3.txt" 2>&1
cat > /tmp/dump2.resc <<'EOF'
include @/work/p/Dump2.cs
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "dump2: Miscellaneous.Dump2 @ sysbus 0x50000000"
quit
EOF
timeout 120 renode --disable-xwt --console -e "include @/tmp/dump2.resc" > "$out/dump2.log" 2>&1 < /dev/null
echo done > "$out/done.txt"