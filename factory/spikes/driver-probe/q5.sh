#!/bin/bash
set -u
mkdir -p /workspace/output
cd /work/p
. /work/p/common.sh
mkbuild 5 -DEXTRA_DTC_OVERLAY_FILE=/work/p/spi1.overlay
runrenode q5 q5.resc
echo "== UART q5"; cat /workspace/output/uart_q5.log 2>/dev/null
echo "== MODEL q5"; cat /workspace/output/model_q5.log 2>/dev/null
