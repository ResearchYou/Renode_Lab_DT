#!/usr/bin/env bash
# Build the spike node once and run e1-e5 against the fixed LabSTMCAN model.
#
#   bash run_spike.sh /tmp/results
#   RUN_ONLY=e3 bash run_spike.sh /tmp/results -n   # one experiment, no analysis (development)
#
# Results land in the given directory (default: ./results) as <experiment>/run/,
# with summary.json from analyze.py. e5 runs twice for the determinism check.
# A run fails on `error executing` in Renode's output or on an unexpected exit.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="${1:-$ROOT/results}"
[ "${2:-}" = "-n" ] && NO_ANALYSE=1
ELF="$OUT/build/node/zephyr/zephyr.elf"
REPL_DIR="$OUT/build/repl"
REPL="$REPL_DIR/board.repl"
QUANTUM_US="${QUANTUM_US:-100}"
# Host timeout <0, the .lab timeout minus 60.
E1_SECONDS=3
E2_SECONDS=3
E3_SECONDS=3
E4_SECONDS=2
E5_SECONDS="${E5_SECONDS:-20}"  # override for development, e.g. RUN_ONLY=e5 E5_SECONDS=2
E1_TIMEOUT=150
E3_TIMEOUT=864
E5_TIMEOUT=1400

# A partial run (RUN_ONLY) keeps what earlier partial runs collected.
if [ -n "${RUN_ONLY:-}" ]; then
    rm -rf "$OUT/build" "$OUT/$RUN_ONLY" "$OUT/summary.json"
else
    rm -rf "$OUT"/build "$OUT"/e[1-5]* "$OUT"/summary.json
fi
mkdir -p "$OUT/build"

# Board .repl directory whose stm32f4.repl names CAN.LabSTMCAN; the board files
# include their siblings by relative name, so the whole directory must travel.
mkdir -p "$REPL_DIR"
sed 's/CAN\.STMCAN/CAN.LabSTMCAN/g' /opt/renode/platforms/cpus/stm32f4.repl > "$REPL_DIR/stm32f4-lab.repl"
cp /opt/renode/platforms/boards/stm32f4_discovery*.repl "$REPL_DIR/"
sed -i "s#\"platforms/cpus/stm32f4.repl\"#\"$REPL_DIR/stm32f4-lab.repl\"#" "$REPL_DIR/"*.repl
cp "$REPL_DIR/stm32f4_discovery-kit.repl" "$REPL"
echo "== model: $(grep -h -c LabSTMCAN "$REPL_DIR"/*.repl | tr '\n' ' ')"

echo "== build"
west build -p always -b stm32f4_disco -d "$OUT/build/node" "$ROOT/node" \
    -- -DEXTRA_DTC_OVERLAY_FILE="$ROOT/node/app.overlay" > "$OUT/build.log" 2>&1 || {
    grep -m5 -B2 -A8 -i "error" "$OUT/build.log"
    exit 1
}
echo "== build ok"

# One run: NAME EXPERIMENT TIMEOUT RUN_NO
run_one() {
    local name="$1" experiment="$2" timeout_s="$3" run_no="${4:-0}"
    local dir="$OUT/$name/run$run_no"
    local EXPERIMENT_SECONDS
    case "$experiment" in
        e1) EXPERIMENT_SECONDS=$E1_SECONDS ;;
        e2) EXPERIMENT_SECONDS=$E2_SECONDS ;;
        e3) EXPERIMENT_SECONDS=$E3_SECONDS ;;
        e4) EXPERIMENT_SECONDS=$E4_SECONDS ;;
        e5) EXPERIMENT_SECONDS=$E5_SECONDS ;;
    esac
    mkdir -p "$dir"
    python3 "$ROOT/gen_resc.py" --experiment "$experiment" --quantum-us "$QUANTUM_US" \
            --seconds "$EXPERIMENT_SECONDS" --elf "$ELF" --repl "$REPL" --out-dir "$dir" > /dev/null
    local start
    start=$SECONDS
    timeout "$timeout_s" /usr/bin/time -v -o "$dir/time.txt" renode --disable-xwt --console \
        -e "include @$dir/run.resc" < /dev/null > "$dir/renode.out" 2>&1 && echo 0 > "$dir/exit" \
        || echo $? > "$dir/exit"
    echo "$((SECONDS - start))" > "$dir/wall_s"
    local rc
    rc=$(cat "$dir/exit")
    if [ "$rc" -ne 0 ]; then
        echo "!! $name/run$run_no renode exit $rc"
        tail -5 "$dir/renode.out"
        return 1
    fi
    if grep -q "error executing" "$dir/renode.out"; then
        echo "!! $name/run$run_no: error executing"
        grep -m3 -A3 "error executing" "$dir/renode.out"
        return 1
    fi
}

# RUN_ONLY=e1 runs just that experiment, for development.
wanted() { [ -z "${RUN_ONLY:-}" ] || [ "${RUN_ONLY}" = "$1" ]; }

if wanted e1; then
    echo "== e1 latency (3 virtual s)"
    run_one e1-q100 e1 "$E1_TIMEOUT"
    if [ -d "$OUT/e1-q10" ]; then
        echo "-- e1-q10 already present, kept"
    else
        QUANTUM_US=10 run_one e1-q10 e1 "$E1_TIMEOUT"
    fi
fi
if wanted e2; then
    echo "== e2 simultaneous (3 virtual s)"
    run_one e2 e2 "$E1_TIMEOUT"
fi
if wanted e3; then
    echo "== e3 gateway (5 virtual s)"
    run_one e3 e3 "$E3_TIMEOUT"
fi
if wanted e4; then
    echo "== e4 alone (2 virtual s)"
    run_one e4 e4 "$E1_TIMEOUT"
fi
if wanted e5; then
    echo "== e5 load (20 virtual s, twice)"
    run_one e5-a e5 "$E5_TIMEOUT"
    run_one e5-b e5 "$E5_TIMEOUT"
fi

if [ -n "${NO_ANALYSE:-}" ]; then
    exit 0
fi
echo "== analysis"
python3 "$ROOT/analyze.py" "$OUT" | tee "$OUT/summary.json"

# One SUMMARY line per experiment that ran, read back from summary.json.
python3 - "$OUT/summary.json" "${RUN_ONLY:-}" <<'PY'
import json, sys
summary = json.load(open(sys.argv[1]))
only = sys.argv[2]
def ran(name):
    return (not only) or only == name
e3 = summary.get("e3") or {}
if ran("e3") and e3.get("run"):
    print(f"SUMMARY e3 sent={e3['sent']} forwarded={e3['forwarded']} "
          f"received={e3['received']} lost={e3['lost']}")
e5a = summary.get("e5_run_a") or {}
if ran("e5") and e5a.get("run"):
    identical = summary.get("e5_logs_identical") is True
    print(f"SUMMARY e5 sent={e5a['sent_total']} received={e5a['received_total']} "
          f"lost={e5a['lost']} identical={str(identical).lower()}")
PY
