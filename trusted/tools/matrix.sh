#!/usr/bin/env bash
# The mutation matrix: every row of trusted/mutations/EXPECTED (level 2) at several phases in
# one pod, two scenario runs at a time. Each firmware is built once, each phase's BC once.
# matrix_rows.py compares each run with its row; a build failure or a void run is a MISMATCH.
# Environment: REPO, OUT, PHASES, NAMES (some rows only), PAR. Output per phase in
# $OUT/phase-<p>.txt. Exit 0 only when every row matched at every phase.
set -euo pipefail
REPO="${REPO:-/work/repo}"
OUT="${OUT:-/tmp/hc14-matrix}"
PHASES="${PHASES:-0 1250 5000 8750}"
PAR="${PAR:-2}"
W=/tmp/hc14-matrix-work
rm -rf "$W"; mkdir -p "$W" "$OUT" "$OUT/logs" "$OUT/work"
cp -r "$REPO" "$W/r"
R="$W/r"; HERE="$R/trusted"

# NAMES="a b" runs a few rows only; the default is every row.
if [ -n "${NAMES:-}" ]; then
    read -r -a names <<< "$NAMES"
else
    mapfile -t names < <(python3 "$HERE/tools/matrix_rows.py" names)
fi
N=${#names[@]}

for name in "${names[@]}"; do
    python3 "$HERE/tools/mutant_tree.py" "$name" "$W/src-$name" --repo "$R"
done

build_fc() {
    local name="$1"
    (cd "$HERE" && west build -p always -b stm32f4_disco -d "$W/b-fc-$name" "$W/src-$name" -- \
        -DCONFIG_HALO_LEVEL=2) > "$OUT/build-fc-$name.log" 2>&1 || {
        tail -20 "$OUT/build-fc-$name.log"; return 1; }
}
pids=()
for name in "${names[@]}"; do
    build_fc "$name" &
    pids+=($!)
    if [ "${#pids[@]}" -ge 2 ]; then wait "${pids[@]}" || true; pids=(); fi
done
if [ "${#pids[@]}" -gt 0 ]; then wait "${pids[@]}" || true; fi

build_bc() {
    local p="$1"
    (cd "$HERE" && west build -p always -b stm32f4_disco -d "$W/bc-p$p" bc -- \
        -DHALO_SCI_N=512 -DCONFIG_HALO_LEVEL=2 -DHALO_PHASE_US="$p") \
        > "$OUT/build-bc-p$p.log" 2>&1 || { tail -20 "$OUT/build-bc-p$p.log"; return 1; }
}
pids=()
for p in $PHASES; do
    build_bc "$p" & pids+=($!)
    if [ "${#pids[@]}" -ge 2 ]; then wait "${pids[@]}" || true; pids=(); fi
done
if [ "${#pids[@]}" -gt 0 ]; then wait "${pids[@]}" || true; fi

run_one() { # phase idx
    local p="$1" idx="$2" name="${names[$idx]}"
    local work="$OUT/work/p$p-$name" log="$OUT/logs/p$p-$name.log"
    env LEVEL=2 HALO_PHASE_US="$p" FC_DIR="$W/src-$name" FC_SHARED_BUILD="$W/b-fc-$name" \
        FC_SRC_SHARED="$W/src-$name" BC_DIR="$W/bc-p$p" WORK="$work" RENODE_TIMEOUT_S=600 \
        bash "$HERE/run_bc.sh" > "$log" 2>&1 || true
    python3 "$HERE/tools/matrix_rows.py" verdict "$name" "$log" > "$OUT/result-p$p-$name.txt" || true
}

for p in $PHASES; do
    pids=()
    for idx in "${!names[@]}"; do
        if [ "${names[$idx]}" = raw_science ]; then continue; fi
        run_one "$p" "$idx" &
        pids+=($!)
        if [ "${#pids[@]}" -ge "$PAR" ]; then wait "${pids[@]}"; pids=(); fi
    done
    if [ "${#pids[@]}" -gt 0 ]; then wait "${pids[@]}"; fi
    for idx in "${!names[@]}"; do
        if [ "${names[$idx]}" = raw_science ]; then run_one "$p" "$idx"; fi
    done
    {
        match=0
        for name in "${names[@]}"; do
            line="$(cat "$OUT/result-p$p-$name.txt")"
            echo "$line"
            case "$line" in *" MATCH") match=$((match + 1)) ;; esac
        done
        echo "MUTATIONS $match/$N MATCH (phase $p)"
    } | tee "$OUT/phase-$p.txt"
done
bad=$(cat "$OUT"/phase-*.txt | grep -c ' MISMATCH$' || true)
echo "MATRIX DONE, $bad mismatch(es)"
[ "$bad" -eq 0 ]
