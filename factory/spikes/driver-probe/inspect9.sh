#!/bin/bash
set -u
out=/workspace/output
mkdir -p "$out"
{
  echo "== pinctrl dtsi files"
  find /opt/zephyrproject/zephyr/dts -name '*pinctrl*' | grep -i stm32f4 | head
  echo "== example board dts pinctrl"
  sed -n '/&pinctrl/,/};/p' /opt/zephyrproject/zephyr/boards/st/stm32c0116_dk/stm32c0116_dk.dts | head -40
  echo "== stm32f4 pinctrl dtsi sample"
  for f in $(find /opt/zephyrproject/zephyr/dts -name '*pinctrl*' | grep -i stm32f4 | head -2); do echo "--- $f"; grep -n -A5 -E "spi1_sck|spi1_miso|i2c1_scl" "$f" | head -40; done
  echo "== stm32f407 pinctrl include from board"
  grep -rn "pinctrl" /opt/zephyrproject/zephyr/boards/st/stm32f4_disco/stm32f4_disco.dts | head
} > "$out/inspect9.txt" 2>&1
echo done > "$out/done.txt"
