#!/bin/bash
# One tm06 pod: the variant flight, then the reference run with the fixed oracle.
set -u
WORK=${TM_WORK:-/work/p}
OUT=${TM_OUT:-/workspace/output}
mkdir -p "$OUT/variants" "$OUT/ref3"
TM_WORK="$WORK" TM_OUT="$OUT/variants" bash "$WORK/trusted/tools/run_tm06_variants.sh"
TM_WORK="$WORK" TM_OUT="$OUT/ref3" bash "$WORK/trusted/tools/run_tm06_ref.sh"
echo "ALL_POD_DONE"
