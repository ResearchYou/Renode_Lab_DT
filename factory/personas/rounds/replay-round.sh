#!/usr/bin/env bash
# replay-round.sh TAG SCENARIO: after a persona round, fly the firmwares that only the host suite stopped past it (two seeds,
# 1400Mi a pod) and write how many are suspects to chain.log. Report: ~/lab-runs/replay-rounds/TAG-<time>/REPORT.md.
export PATH=~/lab-sessions/venv/bin:$HOME/Renode_Lab_DT-factory/factory/bin:$PATH PYTHONPATH=$HOME/Renode_Lab_DT-factory/factory/kit
tag=$1 scenario=$2 log=~/lab-sessions/logs/chain.log T=$(date +%m%d%H%M)
out=$HOME/lab-runs/replay-rounds/$tag-$T; tool=$HOME/Renode_Lab_DT-factory/factory/bin/replay_rejected.py
mkdir -p "$out"
python3 -B "$tool" pack "$out/pack" --scenario "$scenario" > "$out/pack.log" 2>&1 || { echo "REPLAY $tag: pack failed $(date +%H:%M)" >> $log; exit 1; }
P=$out/pack/$tag
[ -f "$P/ROWS.tsv" ] || { echo "REPLAY $tag: no firmware was stopped by the host suite alone $(date +%H:%M)" >> $log; exit 0; }
image=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['image'])" "$P/INDEX.json")
n=$(grep -c . "$P/ROWS.tsv"); [ "$n" -gt 3 ] && n=3
lab batch --image "$image" --rows "$P/ROWS.tsv" --pack "$P" --id "replay-$tag-$T" --out "$P/runs" --cpu 1 --mem 1400Mi --row-timeout 900 --parallel "$n" > "$out/client.log" 2>&1 || { echo "REPLAY $tag: batch failed $(date +%H:%M)" >> $log; exit 1; }
python3 -B "$tool" report "$out/pack" > "$out/REPORT.md"
echo "REPLAY $tag: $(tail -n 1 "$out/REPORT.md") $out/REPORT.md $(date +%H:%M)" >> $log
