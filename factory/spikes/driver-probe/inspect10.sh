#!/bin/bash
set -u
out=/workspace/output
mkdir -p "$out"
{
  echo "== spi.h 1-180"
  sed -n '1,180p' /opt/zephyrproject/zephyr/include/zephyr/drivers/spi.h
  echo "== spi.h cs macros"
  grep -n -B3 -A10 "DT_SPI_DEV_HAS_CS_GPIOS\|spi_cs_is_gpio\|SPI_CS_CONTROL_INIT(" /opt/zephyrproject/zephyr/include/zephyr/drivers/spi.h | head -80
  echo "== spi_context cs config"
  grep -n -B3 -A25 "spi_context_config_cs\|spi_cs_is_gpio" /opt/zephyrproject/zephyr/drivers/spi/spi_context.h | head -80
  echo "== spi_stm32 config cs"
  grep -n -B5 -A20 "struct spi_stm32_config\|cs_is_gpio\|spi_context_init" /opt/zephyrproject/zephyr/drivers/spi/spi_stm32.c | head -80
} > "$out/inspect10.txt" 2>&1
echo done > "$out/done.txt"
