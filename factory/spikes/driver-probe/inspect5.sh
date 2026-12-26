#!/bin/bash
set -u
out=/workspace/output
mkdir -p "$out"
{
  echo "== spi.h 180-420"
  sed -n '180,420p' /opt/zephyrproject/zephyr/include/zephyr/drivers/spi.h
  echo "== spi.h 430-560"
  sed -n '430,560p' /opt/zephyrproject/zephyr/include/zephyr/drivers/spi.h
  echo "== i2c.h config macros"
  grep -n -B3 -A8 "I2C_MODE_CONTROLLER\|I2C_SPEED_SET" /opt/zephyrproject/zephyr/include/zephyr/drivers/i2c.h | head -60
  echo "== spi_stm32 complete and cs"
  sed -n '1095,1235p' /opt/zephyrproject/zephyr/drivers/spi/spi_stm32.c
  echo "== spi_stm32 config init cs"
  grep -n -B5 -A25 "spi_stm32_config.*=\|SPI_CONFIG\|cs_control_on\|cs.gpio" /opt/zephyrproject/zephyr/drivers/spi/spi_stm32.c | head -80
} > "$out/inspect5.txt" 2>&1
echo done > "$out/done.txt"