#!/bin/bash
# Run 1: build everything, two equal runs of 60 virtual seconds at 100 us (P1, P2), then 5 virtual seconds
# for each gateway with one network limit lowered to 2.
set -u
cd "$(dirname "$0")"
bash build.sh gw c1 c2 dev || exit 1
variants="gw-ctx2 gw-conn2 gw-poll2"
bash build.sh $variants
for name in a b; do
  python3 probe_run.py $name || echo "RUNNER_FAIL $name"
  [ -s /workspace/output/$name/c1.log ] || { echo "NO_BOOT $name"; grep -m5 ERROR /workspace/output/$name/renode.log; exit 1; }
done
for v in $variants; do
  [ -f /workspace/output/fw/$v.elf ] && { python3 probe_run.py $v --gw $v --seconds 5 || echo "RUNNER_FAIL $v"; }
done
cd /workspace/output
python3 /work/p/analyze.py a b $(ls -d gw-*/ 2>/dev/null | tr -d /)
for f in gw.log c1.log c2.log d1.log d2.log frames.txt; do
  if cmp -s a/$f b/$f; then echo "CMP same $f $(wc -l < a/$f) lines"; else echo "CMP DIFFERENT $f"; cmp a/$f b/$f; fi
done
head -n 40 fw/gw.config
