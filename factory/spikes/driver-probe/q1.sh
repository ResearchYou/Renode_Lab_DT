#!/bin/bash
set -u
mkdir -p /workspace/output
cd /work/p
. /work/p/common.sh
mkbuild 1
runrenode q1 q1.resc
echo "== UART q1"; cat /workspace/output/uart_q1.log 2>/dev/null
echo "== MODEL q1"; cat /workspace/output/model_q1.log 2>/dev/null
