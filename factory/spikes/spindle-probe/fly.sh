#!/bin/bash
# bash fly.sh RUNID ROW...   one pod; outputs in ~/lab-runs/mt01/<RUNID>/output/output/
id=$1; shift
here=$(dirname "$(readlink -f "$0")")
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware "$here" --firmware-path /work/p \
  --cpu 2 --mem 3Gi --timeout "${TMO:-1500}" --collect /workspace/output --id "$id" --out ~/lab-runs/mt01/"$id" \
  --cmd "${PRE:-true}; LIMIT=${LIMIT:-400} bash /work/p/run.sh $*" > ~/lab-scratch/mt01/"$id".out 2>&1
echo "$id exit=$?"
