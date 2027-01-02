#!/bin/bash
# What GhostTag's quantum of 10 us costs: the level 3 reference, sector 0, as the image flies it and with 50, 100 and 200 us; then 100 us without the watch on the journal's writes.
F=$HOME/Renode_Lab_DT-factory/factory
export PATH=$HOME/lab-sessions/venv/bin:$F/bin:$PATH
read -r -d '' CMD <<'C'
S=/workspace/scripts/generate_swarm_resc.py
one() {
  sed -i "s/SetGlobalQuantum \"[0-9.]*\"/SetGlobalQuantum \"$1\"/" $S
  d=/tmp/keep/$2; mkdir -p $d; rm -rf /workspace/output/*
  a=$(cat /sys/fs/cgroup/cpu.stat | awk '/^usage_usec/{print $2}')
  COUNT_JOURNAL_WRITES=$3 bash /workspace/scripts/entrypoint.sh > $d/log.txt 2>&1; rc=$?
  b=$(cat /sys/fs/cgroup/cpu.stat | awk '/^usage_usec/{print $2}')
  echo "$2 quantum=$(grep -o 'SetGlobalQuantum "[0-9.]*"' $S) watch=$3 rc=$rc cpu=$(( (b-a)/1000000 )) s $(date +%H:%M:%S)"
  grep -iE "processor|FAIL|PASS" $d/log.txt | head -20
  cp -r /workspace/output/. $d/
}
one 0.00001 q10 1
one 0.0001 q100 1
one 0.00005 q50 1
one 0.0002 q200 1
one 0.0001 q100nowatch 0
mkdir -p /workspace/output/gtq; cp -r /tmp/keep/. /workspace/output/gtq/
C
lab run --image renode-lab/ghosttag:gt28-l3 --firmware "$HOME/lab-runs/gt28/packb/l3/base" --env TAG_COUNT=6 --env SIMULATION_SECONDS=8 --env SECTOR_INDEX=0 --env GHOSTTAG_LEVEL=3 --cpu 1 --mem 2Gi --timeout 5400 \
  --collect /workspace/output --id gtq1 --out "$HOME/lab-runs/gtq1" --cmd "$CMD" </dev/null
echo "rc=$?"
