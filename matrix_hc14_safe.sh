#!/usr/bin/env bash
# hc14 item 6 matrix: all rows of trusted/mutations/EXPECTED (level 2) at several phases in
# one pod, two scenario runs at a time. Each FC mutation is built once; each phase's BC once.
# Compares with the same must-fail + sometimes: rule as run_mutations.sh. Output per phase in
# $OUT/phase-<p>.txt and a summary at the end.
set -euo pipefail
REPO="${REPO:-/work/repo}"
OUT="${OUT:-/tmp/hc14-matrix}"
PHASES="${PHASES:-0 1250 5000 8750}"
PAR="${PAR:-2}"
W=/tmp/hc14-matrix-work
rm -rf "$W"; mkdir -p "$W" "$OUT" "$OUT/logs" "$OUT/work"
cp -r "$REPO" "$W/r"
R="$W/r"; HERE="$R/trusted"
EXPECTED="$HERE/mutations/EXPECTED"

# name -> must ids, sometimes ids
names=(); musts=(); somes=()
while read -r name verdict rest || [ -n "${name:-}" ]; do
    [ -n "${name:-}" ] || continue
    must="${rest%%sometimes:*}"
    ids="$(printf '%s %s' "$verdict" "$must" | sed -n 's/^L[12] FAIL: *//p')"
    if [ "$ids" = "-" ] || [ "$ids" = "none" ]; then ids=""; fi
    ids="$(printf '%s' "$ids" | xargs 2>/dev/null || true)"
    some=""
    case "$rest" in
        *sometimes:*)
            some="$(printf '%s' "$rest" | sed 's/.*sometimes: *//; s/(.*//')"
            some="$(printf '%s' "$some" | xargs 2>/dev/null || true)" ;;
    esac
    names+=("$name"); musts+=("$ids"); somes+=("$some")
done < "$EXPECTED"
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
    local p="$1" idx="$2" name="${names[$idx]}" ids="${musts[$idx]}" some="${somes[$idx]}"
    local work="$OUT/work/p$p-$name" log="$OUT/logs/p$p-$name.log"
    env LEVEL=2 HALO_PHASE_US="$p" FC_DIR="$W/src-$name" FC_SHARED_BUILD="$W/b-fc-$name" \
        FC_SRC_SHARED="$W/src-$name" BC_DIR="$W/bc-p$p" WORK="$work" RENODE_TIMEOUT_S=600 \
        bash "$HERE/run_bc.sh" > "$log" 2>&1 || true
    local got
    got="$(sed -n '/^== checks/,$p' "$log" | awk -F: '$2 ~ /^ FAIL/ {gsub(/ /, "", $1); printf "%s%s", sep, $1; sep=" "}')"
    local exp="$ids"
    if [ -n "$some" ]; then exp="${ids:+$ids }sometimes: $some"; fi
    local ok=1 id
    for id in $ids; do case " ${got} " in *" $id "*) ;; *) ok=0 ;; esac; done
    for id in $got; do case " ${ids} ${some} " in *" $id "*) ;; *) ok=0 ;; esac; done
    if [ "$ok" = 1 ]; then
        printf "MUTATION %s: expected FAIL %s got FAIL %s MATCH\n" "$name" "${exp:-none}" "${got:-none}" \
            > "$OUT/result-p$p-$name.txt"
    else
        printf "MUTATION %s: expected FAIL %s got FAIL %s MISMATCH\n" "$name" "${exp:-none}" "${got:-none}" \
            > "$OUT/result-p$p-$name.txt"
    fi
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
echo "MATRIX DONE"