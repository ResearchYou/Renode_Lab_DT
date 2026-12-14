#!/usr/bin/env bash
# run_spike.sh: one spike step inside the image (tree already at /tmp/p).
#   TRIAL=1 runs 1 virtual s on five machines and checks every node.
#   otherwise the cost table of step 2: 5 virtual s, six CPU/machine/quanta cells.
# The summary of every cell, with the run's wall time and peak, goes to
# /tmp/r/../results/summary.json (collected back as results/summary.json).
set -uo pipefail
cd /tmp/p || exit 1
R=/tmp/r
RES=/tmp/p/results
mkdir -p "$RES"
west build -p always -b stm32f4_disco -d /tmp/b node > /tmp/b.log 2>&1 ||
    { grep -E 'error' /tmp/b.log | head; tail -5 /tmp/b.log; exit 1; }
grep -cE 'warning:' /tmp/b.log
ELF=/tmp/b/zephyr/zephyr.elf

run_cell() { # name machines quantum cpu mem
    local name="$1" machines="$2" quantum="$3" cpu="$4" mem="$5"
    local dir="$R/$name"
    mkdir -p "$dir"
    python3 gen_resc.py --experiment base --quantum-us "$quantum" --seconds 5 --stop 6 \
        --elf "$ELF" --out-dir "$dir" --machines "$machines" || return 1
    local start
    start=$(date +%s.%N)
    /usr/bin/time -v -o "$dir/time.txt" timeout 2500 renode --disable-xwt --console "$dir/spike.resc" \
        > "$dir/renode.out" 2>&1
    echo "renode-exit=$?" >> "$dir/time.txt"
    # renameat across /tmp/r and /tmp/r/results left empty bases under this
    # sandbox's overlay, so the cell is copied over the summary instead.
    local wall KEEP
    wall=$(echo "$(date +%s.%N) - $start" | bc)
    KEEP="$wall"
    echo "cell $name wall=$wall"
    grep -E 'Elapsed|Maximum resident|Exit status' "$dir/time.txt"
    echo "cell $name RX n0=$(grep -c ' RX ' "$dir/n0.log" 2>/dev/null) n1=$(grep -c ' RX ' "$dir/n1.log" 2>/dev/null) FWD n3=$(grep -c ' FWD ' "$dir/n3.log" 2>/dev/null)"
    python3 - "$name" "$KEEP" <<'PY'
import json
import re
import sys
from pathlib import Path

name = sys.argv[1]
run = Path("/tmp/r") / name
time_text = (run / "time.txt").read_text()
wall = re.search(r"Elapsed \(wall clock\).*? (?:(\d+):)?(\d+):([\d.]+)", time_text)
rss = re.search(r"Maximum resident set size \(kbytes\): (\d+)", time_text)
out = (run / "renode.out").read_text(errors="replace")
logs = {p.name.split(".")[0]: p.read_text(errors="replace").splitlines() for p in run.glob("n[0-9].log")}
report = {
    "name": name,
    # name is cell-<machines with "-" for ",">-<quantum>us
    "machines": name[len("cell-"):].replace("-", ",") if "-" in name[len("cell-"):] else name.split("-")[-2],
    "quantum_us": int(name.rsplit("-", 1)[-1].replace("us", "")),
    # /usr/bin/time's own clock is sampled at about 1 Hz and reads 0.00 for
    # these runs; the shell clock around the call is the wall time.
    "wall_s": round(float(sys.argv[2]), 2),
    "time_v_s": round(int(wall[1] or 0) * 3600 + int(wall[2]) * 60 + float(wall[3]), 2),
    "peak_gib": round(int(rss[1]) / 1024 ** 2, 2) if rss else None,
    "node_lines": {k: len(v) for k, v in sorted(logs.items())},
    "boot": {k: [line for line in v if " BOOT " in line] for k, v in sorted(logs.items())},
    "starts": {k: sum(" START " in line for line in v) for k, v in sorted(logs.items())},
    "net_fwd": sum(" FWD " in line for line in logs.get("n3", [])),
    "rx": {k: sum(" RX " in line for line in v) for k, v in sorted(logs.items()) if k in ("n0", "n1")},
    "fwd": sum(" FWD " in line for line in logs.get("n3", [])),
    "last_rxstat": {k: [line for line in v if " RXSTAT " in line][-1:] for k, v in sorted(logs.items())},
    "net_load": [line for line in logs.get("n3", []) if " LOAD busy_us" in line],
    "load": [line for line in logs.get("n2", []) if " LOAD busy_us" in line],
    "step_late": sum(" STEP_LATE " in line for line in logs.get("n2", [])),
    "non_existing": sum("non existing peripheral" in line for line in out.splitlines()),
}
report["wall_s_per_virtual_s"] = round(report["wall_s"] / 5, 2)
summary = Path("/tmp/r/results") / "summary.json"
data = json.loads(summary.read_text()) if summary.is_file() else {}
data[name] = report
summary.parent.mkdir(parents=True, exist_ok=True)
summary.write_text(json.dumps(data, indent=2, sort_keys=True))
PY
}

trial() {
    local dir="$R/trial"
    mkdir -p "$dir"
    python3 gen_resc.py --experiment base --quantum-us 100 --seconds 1 --stop 1.2 \
        --elf "$ELF" --out-dir "$dir" || return 1
    local start
    start=$(date +%s.%N)
    /usr/bin/time -v -o "$dir/time.txt" timeout 1200 renode --disable-xwt --console "$dir/spike.resc" \
        > "$dir/renode.out" 2>&1
    echo "renode-exit=$? wall=$(echo "$(date +%s.%N) - $start" | bc)"
    grep -E 'Elapsed|Maximum resident|Exit status' "$dir/time.txt"
    for f in "$dir"/n*.log; do printf '%s lines=%s ' "$f" "$(grep -c . "$f")"; grep ' BOOT \| START \| LOAD \| FATAL ' "$f" | head -2; done
    echo "LOAD lines: $(grep -c ' LOAD busy_us' "$dir/n3.log")"
    # RX per receiver and FWD on n3: n0/n1 receive on line 0, n2 receives on n3's
    # second line, n3 forwards. RXSTAT shows where bytes and frames are lost.
    for name in n0 n1 n2 n3; do
        f="$dir/$name.log"
        echo "RX $name: $(grep -c ' RX ' "$f")  RXOUT: $(grep -c ' RXOUT ' "$f")  FWD: $(grep -c ' FWD ' "$f")"
        echo "RXSTAT $name:"; grep ' RXSTAT ' "$f"
        echo "kind counts $name:"; awk '{print $2}' "$f" | sort | uniq -c | sort -rn | head -12
    done
    echo "non existing peripheral warnings: $(grep -c 'non existing peripheral' "$dir/renode.out")"
    cp "$dir/time.txt" "$RES/trial.time.txt"
    cp "$dir/renode.out" "$RES/trial.renode.out"
}

if [ "${TRIAL:-0}" = 1 ]; then
    trial
else
    run_cell cost-n01-100us n0,n1 100 4 6Gi
    run_cell cost-n01-1000us n0,n1 1000 4 6Gi
    run_cell cost-n0123-100us n0,n1,n2,n3 100 4 6Gi
    run_cell cost-n0123-1000us n0,n1,n2,n3 1000 4 6Gi
    run_cell cost-all-100us n0,n1,n2,n3,n4 100 4 6Gi
    run_cell cost-all-1000us n0,n1,n2,n3,n4 1000 4 6Gi
fi