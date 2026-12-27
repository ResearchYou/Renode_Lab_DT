#!/bin/bash
set -u
mkdir -p /workspace/output
cd /work/p
. /work/p/common.sh
mkbuild 2
for v in normal nodev refuse hold; do
  runrenode "q2_$v" "q2_$v.resc" 60
  echo "== UART q2_$v"; cat "/workspace/output/uart_q2_$v.log" 2>/dev/null
  echo "== MODEL q2_$v"; cat "/workspace/output/model_q2_$v.log" 2>/dev/null
done
