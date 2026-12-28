#!/bin/bash
# bash fly.sh RUNID ROW...   one pod; outputs in ~/lab-runs/mt02/<RUNID>/output/output/
id=$1; shift
here=$(dirname "$(readlink -f "$0")")
export PATH=$HOME/lab-sessions/venv/bin:$HOME/Renode_Lab_DT-factory/factory/bin:$PATH
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware "$here" --firmware-path /work/p \
  --cpu 2 --mem 3Gi --timeout "${TMO:-1200}" --collect /workspace/output --id "$id" --out ~/lab-runs/mt02/"$id" \
  --cmd "LIMIT=${LIMIT:-300} bash /work/p/run.sh $*" > ~/lab-scratch/mt02/"$id".out 2>&1
rc=$?
echo "$id exit=$rc" >> ~/lab-scratch/mt02/"$id".out
