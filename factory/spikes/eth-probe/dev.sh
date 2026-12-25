#!/bin/bash
set -u
cd /work/p
mkdir -p /workspace/output
echo "== platform/diagnostics"
grep -n "usart1" /opt/renode/platforms/cpus/stm32f746.repl | head -5
grep -n -i "flash:" /opt/renode/platforms/cpus/stm32f746.repl | head -5
grep -rli "pcap\|PacketLogger" /opt/renode 2>/dev/null | head -20
find /opt/renode -maxdepth 2 -type f | head -30
bash /work/p/build.sh server client || exit 1
python3 /work/p/runner.py short --timeout 180 --cpu-budget 150 || true
python3 /work/p/runner.py short-dist --timeout 180 --cpu-budget 150 || true
bash /work/p/probe_capture.sh || true
