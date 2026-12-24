#!/usr/bin/env bash
# Queue VanGate cluster runs: keeps at most 3 vg02-* lab runs active across the session.
# usage: run_queue.sh "tag|gw|gw_dir|seed|seconds|opts" ...   (opts may be empty)
#        or "tag|shift|kind|seed|seconds|" for lab_run.sh shift
set -u
mkdir -p "$HOME/lab-runs/vg02"
specs=("$@")
n=${#specs[@]}
idx=0
pids=()
active_count() {
    ps -eo cmd= | grep '^bash /home/ultra/.local/bin/lab run' | \
        grep -o -- '--id vg02-[A-Za-z0-9_-]*' | sort -u | wc -l
}
launch() {
    local spec="$1"
    local tag mode a b c d
    IFS='|' read -r tag mode a b c d <<< "$spec"
    local cmdline
    if [ "$mode" = "gw" ]; then
        cmdline="bash /work/trusted/tools/lab_run.sh gw $a $b $c $d"
    elif [ "$mode" = "host" ]; then
        cmdline="bash /work/trusted/tools/lab_run.sh host"
    else
        cmdline="bash /work/trusted/tools/lab_run.sh shift $a $b $c"
    fi
    (
        lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware . \
            --firmware-path /work --cpu 4 --mem 6Gi --id "vg02-$tag" \
            --out "$HOME/lab-runs/vg02/$tag" --collect /tmp/out \
            --cmd "$cmdline" > "$HOME/lab-runs/vg02/$tag.stdout" 2>&1
        echo "LAB_RC=$?" >> "$HOME/lab-runs/vg02/$tag.stdout"
    ) &
    pids+=("$!")
}
while [ "$idx" -lt "$n" ] || [ "${#pids[@]}" -gt 0 ]; do
    while [ "$idx" -lt "$n" ]; do
        current="$(active_count)"
        if [ "$current" -ge 3 ]; then
            break
        fi
        launch "${specs[$idx]}"
        idx=$((idx + 1))
    done
    if [ "${#pids[@]}" -gt 0 ]; then
        wait -n 2>/dev/null || true
        new=()
        for p in "${pids[@]}"; do
            if kill -0 "$p" 2>/dev/null; then
                new+=("$p")
            fi
        done
        pids=("${new[@]}")
    fi
    sleep 2
done
echo QUEUE_DONE
