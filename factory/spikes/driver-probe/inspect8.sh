#!/bin/bash
set -u
out=/workspace/output
mkdir -p "$out"
{
  ls /opt/zephyrproject/zephyr/dts/arm/st/f4/ | head -40
  echo "== pinctrl nodes spi1"
  grep -rn -A4 -B1 "spi1_sck\|spi1_miso" /opt/zephyrproject/zephyr/dts/arm/st/f4/ /opt/zephyrproject/zephyr/dts/arm/st/stm32f4* 2>/dev/null | head -60
  echo "== binding"
  cat /opt/zephyrproject/zephyr/dts/bindings/pinctrl/st,stm32-pinctrl.yaml 2>/dev/null | head -120
  echo "== existing overlay pinctrl examples"
  grep -rln "&pinctrl" /opt/zephyrproject/zephyr/boards/st /opt/zephyrproject/zephyr/tests 2>/dev/null | head -5
} > "$out/inspect8.txt" 2>&1
echo done > "$out/done.txt"
