#!/bin/bash
# rep2: exp4 of the repeatability spike with 150 runs an arm (PREDICTION.md).
export PATH=$HOME/lab-sessions/venv/bin:$HOME/Renode_Lab_DT-factory/factory/bin:$PATH
R=$HOME/lab-runs/rep2
arm() { lab run --image renode-lab/skypatch:sp21-l1 --firmware $R/p --firmware-path /work/p --collect /workspace/output --cpu 1 --mem 1200Mi --timeout 3000 --id rep2-$1 --out $R/$1 --cmd "python3 /work/p/exp4.py --runs 150 --concurrent 1 --load 1 --steps $2 --step-us $3 --timeout 120" > $R/$1.client.log 2>&1; echo "$1 rc=$?"; }
arm steps500 500 1000 & arm steps1 1 500000 & wait
