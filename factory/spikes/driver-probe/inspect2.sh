#!/bin/bash
# Deeper source/platform inspection, text only.
set -u
out=/workspace/output
mkdir -p "$out"
{
  echo "== stm32f4.repl i2c/spi blocks"
  sed -n '120,165p' /opt/renode/platforms/cpus/stm32f4.repl
  echo "== board kit repl"
  cat /opt/renode/platforms/boards/stm32f4_discovery-kit.repl
  echo "== i2c/spi attach examples in platforms"
  grep -rn -E "I2C\.[A-Za-z0-9_]+ @|SPI\.[A-Za-z0-9_]+ @" /opt/renode/platforms | head -40
  echo "== gpio connection examples"
  grep -rn -E "@ *gpio|-> *gpio" /opt/renode/platforms/boards | head -30
  echo "== SPI CS wiring examples"
  grep -rn -i -E "cs *->|-> *gpio" /opt/renode/platforms /opt/renode/tests/platforms 2>/dev/null | head -40
  echo "== possible i2c wiring examples"
  grep -rn -E "@ *i2c[0-9]|@ *spi[0-9]" /opt/renode/platforms /opt/renode/tests/platforms 2>/dev/null | head -40
  echo "== zephyr i2c driver files"
  ls /opt/zephyrproject/zephyr/drivers/i2c/ | grep -i stm32
  echo "== zephyr spi driver files"
  ls /opt/zephyrproject/zephyr/drivers/spi/ | grep -i stm32
  echo "== board dts spi/i2c"
  grep -n -E "i2c|spi" /opt/zephyrproject/zephyr/boards/st/stm32f4_disco/stm32f4_disco.dts
  echo "== soc dtsi i2c1 spi1"
  grep -n -A12 -E "i2c1:|spi1:" /opt/zephyrproject/zephyr/dts/arm/st/f4/stm32f407.dtsi /opt/zephyrproject/zephyr/dts/arm/st/f4/stm32f4.dtsi 2>/dev/null | head -60
  echo "== pinctrl i2c1/spi1"
  grep -n -E "i2c1_scl|i2c1_sda|spi1_sck|spi1_miso|spi1_mosi" /opt/zephyrproject/zephyr/include/zephyr/dt-bindings/pinctrl/stm32f407-pinctrl.h /opt/zephyrproject/zephyr/include/zephyr/dt-bindings/pinctrl/stm32f407v-pinctrl.h /opt/zephyrproject/zephyr/dts/arm/st/f4/stm32f407v*.dtsi 2>/dev/null | head -20
} > "$out/inspect2.txt" 2>&1
mkdir -p "$out/zephyr"
cp /opt/zephyrproject/zephyr/drivers/i2c/i2c_stm32_v1.c /opt/zephyrproject/zephyr/drivers/i2c/i2c_ll_stm32_v1.c \
   /opt/zephyrproject/zephyr/drivers/spi/spi_ll_stm32.c /opt/zephyrproject/zephyr/drivers/spi/spi_context.h \
   "$out/zephyr/" 2>/dev/null
grep -n -A30 "static int i2c_stm32_transfer" /opt/zephyrproject/zephyr/drivers/i2c/i2c_stm32_v1.c > "$out/zephyr/i2c_transfer.txt" 2>&1
grep -n -A40 "int spi_ll_stm32_transceive\|static int transceive\|cs_control\|spi_context_cs_control" /opt/zephyrproject/zephyr/drivers/spi/spi_ll_stm32.c | head -150 > "$out/zephyr/spi_cs.txt" 2>&1
echo done > "$out/done.txt"