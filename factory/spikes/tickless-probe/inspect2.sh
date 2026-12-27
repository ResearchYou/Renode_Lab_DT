#!/bin/bash
set -u
mkdir -p /workspace/output
out=/workspace/output
{
  echo "== repl files"
  find /opt/renode -name "stm32f4*repl" 2>/dev/null
  for f in $(find /opt/renode -name "stm32f4_discovery-kit.repl" -o -name "stm32f4_discovery.repl" 2>/dev/null); do echo "==== $f"; grep -n -i "uart\|systick\|nvic\|cpu" "$f" | head -40; done
  echo "== zephyr dts usart2"
  sed -n '1,40p;110,135p' /opt/zephyrproject/zephyr/boards/st/stm32f4_disco/stm32f4_disco.dts
  echo "== defconfig"
  cat /opt/zephyrproject/zephyr/boards/st/stm32f4_disco/stm32f4_disco_defconfig
} > "$out/inspect2_sources.txt" 2>&1
cat > /tmp/inspect2.resc <<'EOF'
include @/work/p/Inspect2.cs
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "insp: Miscellaneous.Inspect2 @ sysbus 0x50000000"
quit
EOF
timeout 120 renode --disable-xwt --console -e "include @/tmp/inspect2.resc" > "$out/inspect2_renode.log" 2>&1 < /dev/null
echo "RC=$?" >> "$out/inspect2_renode.log"
echo done > "$out/done.txt"