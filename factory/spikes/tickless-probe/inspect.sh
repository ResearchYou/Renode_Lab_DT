#!/bin/bash
# Source and interface inspection in the base image (no firmware build).
set -u
mkdir -p /workspace/output
out=/workspace/output
{
  echo "== zephyr versions"
  ls -d /opt/zephyr* 2>/dev/null
  echo "== tick config in board/soc"
  grep -rn "TICKLESS_KERNEL\|SYS_CLOCK_TICKS_PER_SEC\|CORTEX_M_SYSTICK" /opt/zephyr*/zephyr/boards/st/stm32f4_disco /opt/zephyr*/zephyr/soc/st/stm32/stm32f4x 2>/dev/null | head -40
  echo "== systick driver location"
  find / -name "cortex_m_systick.c" 2>/dev/null
  echo "== board dts console"
  find /opt/zephyr* -path "*stm32f4_disco*" -type f 2>/dev/null | head -30
  grep -rn "chosen\|usart2\|usart1" /opt/zephyr*/zephyr/boards/st/stm32f4_disco/stm32f4_disco_common.dtsi /opt/zephyr*/zephyr/boards/st/stm32f4_disco/*.dts* 2>/dev/null | head -30
  echo "== renode uart/irq/systick repl lines"
  grep -n -i "uart\|systick\|nvic" /opt/renode/platforms/boards/stm32f4_discovery-kit.repl /opt/renode/platforms/boards/stm32f4_discovery.repl 2>/dev/null | head -40
} > "$out/inspect_sources.txt" 2>&1
for f in $(find / -name "cortex_m_systick.c" 2>/dev/null | head -2); do
  echo "==== $f" >> "$out/inspect_sources.txt"
  cat "$f" >> "$out/inspect_sources.txt"
done
cat > /tmp/inspect.resc <<'EOF'
include @/work/p/Inspect.cs
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "insp: Miscellaneous.Inspect @ sysbus 0x50000000"
quit
EOF
timeout 120 renode --disable-xwt --console -e "include @/tmp/inspect.resc" > "$out/inspect_renode.log" 2>&1 < /dev/null
echo "RC=$?" >> "$out/inspect_renode.log"
echo done > "$out/done.txt"