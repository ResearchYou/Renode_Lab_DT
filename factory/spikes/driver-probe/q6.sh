#!/bin/bash
set -u
mkdir -p /workspace/output
cd /work/p
. /work/p/common.sh
mkbuild 6
runrenode q6 q6.resc
echo "== UART q6"; cat /workspace/output/uart_q6.log 2>/dev/null
echo "== MODEL q6"; cat /workspace/output/model_q6.log 2>/dev/null
