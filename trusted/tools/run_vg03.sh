#!/usr/bin/env bash
# Queue vg03 cluster runs (max 1 until 07:30 relay time, max 3 after).
# usage: run_vg03.sh "tag|gw|gw_dir|seed|seconds|opts" ... or "tag|shift|kind|seed|seconds|"
set -u
mkdir -p "$HOME/lab-runs/vg03"
specs=("$@")
n=${#specs[@]}
idx=0
pids=()
active_count() {
    ps -eo cmd= | grep '^bash /home/ultra/.local/bin/lab run' | \
        grep -o -- '--id vg03-[A-Za-z0-9_-]*' | sort -u | wc -l
}
limit_now() {
    if [ "$(date +%H%M)" -lt 0730 ]; then echo 1; else echo 3; fi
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
    elif [ "$mode" = "burst" ]; then
        cmdline="bash /work/trusted/tools/lab_run.sh burst $a"
    else
        cmdline="bash /work/trusted/tools/lab_run.sh shift $a $b $c"
    fi
    (
        lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1 --firmware . \
            --firmware-path /work --cpu ${VG_RUN_CPU:-4} --mem ${VG_RUN_MEM:-6Gi} --id "vg03-$tag" \
            --out "$HOME/lab-runs/vg03/$tag" --collect /tmp/out \
            --cmd "$cmdline" > "$HOME/lab-runs/vg03/$tag.stdout" 2>&1
        echo "LAB_RC=$?" >> "$HOME/lab-runs/vg03/$tag.stdout"
    ) &
    pids+=("$!")
}
while [ "$idx" -lt "$n" ] || [ "${#pids[@]}" -gt 0 ]; do
    while [ "$idx" -lt "$n" ]; do
        lim="$(limit_now)"
        current="$(active_count)"
        if [ "$current" -ge "$lim" ]; then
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