#!/bin/bash
set -u
out=/workspace/output
mkdir -p "$out"
{
  echo "== pinctrl spi1/i2c1 nodes"
  grep -rn -E "spi1_(sck|miso|mosi)|i2c1_(scl|sda)" /opt/zephyrproject/zephyr/dts 2>/dev/null | head -20
  echo "== i2c api"
  grep -n -E "i2c_configure|i2c_write_read|i2c_burst_read|I2C_SPEED_SET|I2C_SPEED_STANDARD|I2C_SPEED_FAST" /opt/zephyrproject/zephyr/include/zephyr/drivers/i2c.h | head -40
  echo "== spi api"
  grep -n -E "spi_transceive|spi_write|spi_read|spi_config|SPI_CS|struct spi_buf" /opt/zephyrproject/zephyr/include/zephyr/drivers/spi.h | head -40
  echo "== spi_stm32 cs control"
  sed -n '855,940p' /opt/zephyrproject/zephyr/drivers/spi/spi_stm32.c
  echo "== spi_context cs"
  grep -n -A20 "spi_context_cs_control" /opt/zephyrproject/zephyr/drivers/spi/spi_context.h | head -50
  echo "== nrf test cs"
  sed -n '25,40p' /opt/renode/tests/platforms/NRF52840.robot
  echo "== i2c driver config option"
  grep -n -E "I2C_STM32_INTERRUPT|config I2C_STM32" /opt/zephyrproject/zephyr/drivers/i2c/Kconfig.stm32 | head -30
} > "$out/inspect4.txt" 2>&1
echo done > "$out/done.txt"