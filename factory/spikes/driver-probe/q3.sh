#!/bin/bash
set -u
mkdir -p /workspace/output
cd /work/p
. /work/p/common.sh
mkbuild 3
runrenode q3_a q3_a.resc
runrenode q3_b q3_b.resc
echo "== UART q3_a"; cat /workspace/output/uart_q3_a.log 2>/dev/null
echo "== MODEL q3_a"; cat /workspace/output/model_q3_a.log 2>/dev/null
echo "== MODEL q3_b"; cat /workspace/output/model_q3_b.log 2>/dev/null
cmp /workspace/output/model_q3_a.log /workspace/output/model_q3_b.log && echo "CMP q3 a b: identical" || echo "CMP q3 a b: DIFFER"
