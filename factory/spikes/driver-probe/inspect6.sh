#!/bin/bash
set -u
out=/workspace/output
mkdir -p "$out"
cat > /tmp/dump3.resc <<'EOF'
include @/work/p/Dump3.cs
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "dump3: Miscellaneous.Dump3 @ sysbus 0x50000000"
quit
EOF
timeout 120 renode --disable-xwt --console -e "include @/tmp/dump3.resc" > "$out/dump3.log" 2>&1 < /dev/null
{
  echo "== custom property gpio connection examples"
  grep -rn -E "[A-Za-z0-9_]+ *-> *gpio[A-Za-z0-9_]*@" /opt/renode/platforms /opt/renode/tests 2>/dev/null | head -30
  echo "== cs-gpios tests lines"
  grep -rn -i "spi\|cs" /opt/renode/tests/platforms/STM32L072.robot | head -20
  echo "== timer/enable stm32f4 repl quantum?"
  grep -rn "Quantum\|SetGlobal" /opt/renode/platforms/cpus/stm32f4.repl /opt/renode/platforms/boards/stm32f4_discovery-kit.repl
} > "$out/inspect6.txt" 2>&1
echo done > "$out/done.txt"