#!/bin/bash
# P3 rows: bash p3.sh RUNID TAG:DEFS SEEDS... ; plans/sNN.plan are motor.py's level 2 plans
id=$1; shift
rows=()
for spec in "$@"; do
  tag=${spec%%/*}; rest=${spec#*/}; defs=${rest%%/*}; seeds=${rest#*/}
  for s in ${seeds//,/ }; do rows+=("$tag-s$s:s$s:$s:20:3:$defs"); done
done
here=$(dirname "$(readlink -f "$0")")
TMO=2400 LIMIT=300 bash "$here/fly.sh" "$id" "${rows[@]}"
