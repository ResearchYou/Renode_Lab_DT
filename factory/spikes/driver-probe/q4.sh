#!/bin/bash
set -u
mkdir -p /workspace/output
cd /work/p
. /work/p/common.sh
mkbuild 4
runrenode q4_a q4_a.resc
runrenode q4_b q4_b.resc
echo "== UART q4_a"; cat /workspace/output/uart_q4_a.log 2>/dev/null
echo "== MODEL q4_a"; cat /workspace/output/model_q4_a.log 2>/dev/null
cmp /workspace/output/model_q4_a.log /workspace/output/model_q4_b.log && echo "CMP q4 a b: identical" || echo "CMP q4 a b: DIFFER"
