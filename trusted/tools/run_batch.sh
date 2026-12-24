#!/usr/bin/env bash
# Run up to three cluster gateway runs at the same time, each in the foreground of its
# subshell; usage: run_batch.sh "tag|gw_dir|seed|seconds|opts" ...
set -u
if [ "$#" -gt 3 ]; then
    echo "at most 3 runs per batch" >&2
    exit 2
fi
mkdir -p "$HOME/lab-runs/vg02"
pids=()
tags=()
for spec in "$@"; do
    IFS='|' read -r tag gw seed secs opts <<< "$spec"
    tags+=("$tag")
    (
        lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware . \
            --firmware-path /work --cpu 4 --mem 6Gi --id "vg02-$tag" \
            --out "$HOME/lab-runs/vg02/$tag" --collect /tmp/out \
            --cmd "bash /work/trusted/tools/lab_run.sh gw $gw $seed $secs $opts" \
            > "$HOME/lab-runs/vg02/$tag.stdout" 2>&1
        echo "LAB_RC=$?" >> "$HOME/lab-runs/vg02/$tag.stdout"
    ) &
    pids+=("$!")
done
for pid in "${pids[@]}"; do
    wait "$pid"
done
for tag in "${tags[@]}"; do
    echo "=== $tag"
    grep -E "^(cluster-period|signal-packing|door-routing|e2e-drop|timeout|firewall|no-flood):|^CHECK_GW_RC|^LAB_RC|error:" \
        "$HOME/lab-runs/vg02/$tag.stdout" | cut -c1-260
done
