#!/bin/bash
# fly B3: bash fly_b3.sh RUNID
id=${1:-helio1-b3c}
here=$(dirname "$(readlink -f "$0")")
export PATH=$HOME/lab-sessions/venv/bin:$HOME/Renode_Lab_DT-factory/factory/bin:$PATH
lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.10.0 --firmware "$here" --firmware-path /work/p \
  --cpu 1 --mem 2Gi --timeout 1800 --collect /workspace/output --id "$id" --out "$HOME/lab-runs/helio1/$id" \
  --cmd "bash /work/p/run_b1fix.sh; bash /work/p/run_b3.sh" > "$HOME/lab-scratch/helio1/$id.out" 2>&1
echo "$id exit=$?" >> "$HOME/lab-scratch/helio1/$id.out"
