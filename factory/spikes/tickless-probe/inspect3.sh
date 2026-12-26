#!/bin/bash
set -u
mkdir -p /workspace/output
out=/workspace/output
{
  echo "== monitor.py uart/watchpoint/hook commands"
  grep -n -i "CharHook\|LineHook\|watchpoint\|SetHook\|LogPeripheralAccess\|uart" /opt/renode/scripts/monitor.py 2>/dev/null | head -60
  echo "== renode python uart module"
  find /opt/renode -path "*renode*" -name "*.py" 2>/dev/null | head -30
} > "$out/inspect3_sources.txt" 2>&1
cat > /tmp/inspect3.resc <<'EOF'
include @/work/p/Inspect3.cs
mach create "n0"
machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl
machine LoadPlatformDescriptionFromString "insp: Miscellaneous.Inspect3 @ sysbus 0x50000000"
quit
EOF
timeout 120 renode --disable-xwt --console -e "include @/tmp/inspect3.resc" > "$out/inspect3_renode.log" 2>&1 < /dev/null
echo "RC=$?" >> "$out/inspect3_renode.log"
echo done > "$out/done.txt"