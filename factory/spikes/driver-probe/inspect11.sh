#!/bin/bash
set -u
out=/workspace/output
mkdir -p "$out"
{
  echo "== stm32f4_discovery repl"
  cat /opt/renode/platforms/boards/stm32f4_discovery.repl
  echo "== additional gpios"
  cat /opt/renode/platforms/boards/stm32f4_discovery-additional_gpios.repl
  echo "== nrf52840dk repl"
  cat /opt/renode/platforms/boards/nrf52840dk_nrf52840.repl
  echo "== lines with -> peripheral.property"
  grep -rn -E -- "-> *[a-zA-Z0-9_]+\.[a-zA-Z0-9_]+" /opt/renode/platforms /opt/renode/tests 2>/dev/null | head -30
  echo "== lines with property -> "
  grep -rn -E "[A-Za-z0-9_]+ *-> *" /opt/renode/tests/platforms/GR712RC.robot /opt/renode/platforms/boards/stm32f7_discovery-bb.repl 2>/dev/null | head -30
  echo "== docs for gpio connections"
  grep -rn -i "gpio.*connection\|-> *gpioPort" /opt/renode/scripts /opt/renode/README* /opt/renode/tests/unit-tests 2>/dev/null | head -20
} > "$out/inspect11.txt" 2>&1
echo done > "$out/done.txt"
