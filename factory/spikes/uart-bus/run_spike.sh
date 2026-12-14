#!/usr/bin/env bash
# UART-hub spike: build the node once, run every experiment, analyze the logs.
# Runs inside renode-lab/base (Zephyr, SDK, Renode, labkit). Writes under $OUT.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="${OUT:-/tmp/spike}"
MACHINES="${MACHINES:-6}"
RUN_SECONDS="${RUN_SECONDS:-5}"
DETERMINISM_SECONDS="${DETERMINISM_SECONDS:-20}"
RENODE_TIMEOUT="${RENODE_TIMEOUT:-1500}"
BASE_QUANTUM_US="${BASE_QUANTUM_US:-100}"
mkdir -p "$OUT"

# --only <dir>... replays existing run directories: no build, no runs.
if [[ "${1:-}" == "--only" ]]; then
    [[ -n "${2:-}" ]] || { echo "usage: $0 [--only RUN_DIR...]" >&2; exit 2; }
    shift
    python3 "$HERE/analyze.py" "$@" >"$OUT/summary.json"
    echo "summary: $OUT/summary.json"
    exit 0
fi
python3 -c 'import labkit' || { echo "labkit is not importable (PYTHONPATH)" >&2; exit 2; }

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

echo "== build"
west build -p always -b stm32f4_disco -d "$work/build" "$HERE/node" >"$work/build.log" 2>&1 \
    || { echo "build failed"; tail -40 "$work/build.log"; exit 1; }
elf="$work/build/zephyr/zephyr.elf"
size "$elf"
# The role word lives at 0x080FC000; the run writes it there after the ELF load.
code_end=$(( $(size "$elf" | awk 'NR == 2 {print $1}') + $(size "$elf" | awk 'NR == 2 {print $2}') ))
if ((code_end >= 0x080FC000)); then
    echo "ELF ends at 0x$(printf '%x' "$code_end"), which overlaps the role word 0x080FC000" >&2
    exit 1
fi

run() {  # name experiment quantum_us seconds
    local name=$1 experiment=$2 quantum=$3 seconds=$4 dir="$OUT/$1" status=0 start
    rm -rf "$dir"
    mkdir -p "$dir"
    echo "== $name: experiment $experiment, quantum ${quantum} us, ${MACHINES} machines, ${seconds} virtual s"
    python3 "$HERE/gen_resc.py" --machines "$MACHINES" --experiment "$experiment" --quantum-us "$quantum" \
        --seconds "$seconds" --elf "$elf" --out-dir "$dir" || return 1
    start=$(date +%s)
    /usr/bin/time -v -o "$dir/time.txt" timeout "$RENODE_TIMEOUT" \
        renode --disable-xwt --console "$dir/spike.resc" >"$dir/renode.out" 2>&1 || status=$?
    echo "   renode exit $status after $(( $(date +%s) - start )) wall s"
    return "$status"
}

ok=0
failed=0
for experiment in 1 2 3 4; do
    if run "q${BASE_QUANTUM_US}_exp${experiment}_s${RUN_SECONDS}" "$experiment" "$BASE_QUANTUM_US" "$RUN_SECONDS"; then
        ok=$((ok + 1))
    else
        failed=$((failed + 1))
    fi
done
for quantum in 10 1000; do
    if run "q${quantum}_exp3_s${RUN_SECONDS}" 3 "$quantum" "$RUN_SECONDS"; then
        ok=$((ok + 1))
    else
        failed=$((failed + 1))
    fi
done
for copy in k1 k2; do
    if run "q${BASE_QUANTUM_US}_exp3_s${DETERMINISM_SECONDS}_${copy}" 3 "$BASE_QUANTUM_US" "$DETERMINISM_SECONDS"; then
        ok=$((ok + 1))
    else
        failed=$((failed + 1))
    fi
done

python3 "$HERE/analyze.py" "$OUT" >"$OUT/summary.json"
echo "== $ok runs ok, $failed failed; summary: $OUT/summary.json"