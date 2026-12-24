#!/usr/bin/env bash
# hc14 item 5 sweep: reference, ref_plus_b3, persona_min and deadlock_fixed_only at both
# levels and 12 phases. Runs inside one lab pod (2 CPU / 4 GiB), two scenario runs at a time.
# Writes one summary line per run to $OUT/summary.tsv and keeps each run's WORK under $OUT/work.
set -euo pipefail
REPO="${REPO:-/work/repo}"
OUT="${OUT:-/tmp/hc14-sweep}"
W=/tmp/hc14-sweep-work
PHASES="${PHASES:-0 1250 2500 3750 5000 6250 7500 8750 100 733 3333 9101}"
LEVELS="${LEVELS:-1 2}"
VARIANTS="${VARIANTS:-reference ref_plus_b3 persona_min deadlock_fixed_only}"
PAR="${PAR:-2}"

rm -rf "$W"; mkdir -p "$W" "$OUT/work" "$OUT/logs"
cp -r "$REPO" "$W/r"
R="$W/r"
HERE="$R/trusted"

python3 "$HERE/tools/mutant_tree.py" ref_plus_b3 "$W/src-b3" --repo "$R"
python3 "$HERE/tools/mutant_tree.py" persona_min "$W/src-persona_min" --repo "$R"

# Build the FC sources into one shared build directory per variant and level.
build_fc() { # variant level src
    local v="$1" l="$2" src="$3" b="$W/b-fc-$v-l$l"
    (cd "$HERE" && west build -p always -b stm32f4_disco -d "$b" "$src" -- \
        -DCONFIG_HALO_LEVEL="$l") > "$OUT/build-fc-$v-l$l.log" 2>&1 || {
        tail -20 "$OUT/build-fc-$v-l$l.log"; return 1; }
}

build_fc reference 2 "$R/reference/firmware" &
build_fc reference 1 "$R/reference/firmware" &
build_fc ref_plus_b3 2 "$W/src-b3" &
build_fc ref_plus_b3 1 "$W/src-b3" &
wait
build_fc persona_min 2 "$W/src-persona_min" &
build_fc persona_min 1 "$W/src-persona_min" &
wait

# Build one BC per (level, phase), two at a time.
build_bc() { # level phase
    local l="$1" p="$2" b="$W/bc-l$l-p$p"
    (cd "$HERE" && west build -p always -b stm32f4_disco -d "$b" bc -- \
        -DHALO_SCI_N=512 -DCONFIG_HALO_LEVEL="$l" -DHALO_PHASE_US="$p") \
        > "$OUT/build-bc-l$l-p$p.log" 2>&1 || { tail -20 "$OUT/build-bc-l$l-p$p.log"; return 1; }
}
bcpids=()
for l in $LEVELS; do
    for p in $PHASES; do
        build_bc "$l" "$p" &
        bcpids+=($!)
        if [ "${#bcpids[@]}" -ge 2 ]; then wait "${bcpids[@]}"; bcpids=(); fi
    done
done
if [ "${#bcpids[@]}" -gt 0 ]; then wait "${bcpids[@]}"; fi

run_one() { # level phase variant
    local l="$1" p="$2" v="$3" id="hc14-sw-$v-l$l-p$p"
    local src fcb bcb work="$OUT/work/$id" log="$OUT/logs/$id.log"
    case "$v" in
        reference) src="$R/reference/firmware"; fcb="$W/b-fc-reference-l$l" ;;
        ref_plus_b3) src="$W/src-b3"; fcb="$W/b-fc-ref_plus_b3-l$l" ;;
        deadlock_fixed_only) src="$W/src-b3"; fcb="$W/b-fc-ref_plus_b3-l$l" ;;
        persona_min) src="$W/src-persona_min"; fcb="$W/b-fc-persona_min-l$l" ;;
    esac
    bcb="$W/bc-l$l-p$p"
    env LEVEL="$l" HALO_PHASE_US="$p" FC_DIR="$src" FC_SHARED_BUILD="$fcb" \
        FC_SRC_SHARED="$src" BC_DIR="$bcb" WORK="$work" RENODE_TIMEOUT_S=600 \
        bash "$HERE/run_bc.sh" > "$log" 2>&1 || true
    python3 - "$log" "$work/evidence-clean.log" "$id" "$l" "$p" "$v" "$OUT/summary.tsv" "$HERE" <<'PY'
import sys, os
sys.path.insert(0, sys.argv[8] + "/tools")
sys.path.insert(0, sys.argv[8] + "/common")
try:
    import halo_check
    text = open(sys.argv[2], errors="replace").read() if os.path.exists(sys.argv[2]) else ""
    checks = halo_check.run_checks(text, int(sys.argv[4]))
    log = halo_check.parse_log(text)
    lats = [r.get("lat", 0) for lines in log.hk.values() for r in lines if "lat" in r]
    late = [r.get("lat", 0) for lines in log.hk.values() for r in lines
            if "lat" in r and r.get("lat", 0) > 2000 and 50 <= r.get("frame", 0) <= 999]
    fails = " ".join(cid for cid, ok, _ in checks if not ok) or "none"
    void = halo_check.void_reason(text)
    if void:
        fails = f"VOID ({void})"
    n = len(lats); ordered = sorted(lats)
    p99 = ordered[-(-99 * n // 100) - 1] if n else 0
    worst = max(lats) if lats else 0
    worst_frame = 0
    for f, lines in log.hk.items():
        for r in lines:
            if r.get("lat", 0) == worst and r.get("frame", 0) >= 50:
                worst_frame = r.get("frame", 0)
    line = f"{sys.argv[3]}\tL{sys.argv[4]}\tp{sys.argv[5]}\t{sys.argv[6]}\tfails={fails}\tlate={len(late)}\tworst_us={worst}\tworst_frame={worst_frame}\tp99_us={p99}\tmax_us={worst}\n"
except Exception as e:
    line = f"{sys.argv[3]}\tL{sys.argv[4]}\tp{sys.argv[5]}\t{sys.argv[6]}\tERROR={e}\n"
with open(sys.argv[7], "a") as f:
    f.write(line)
PY
}

jobs=()
for l in $LEVELS; do
    for p in $PHASES; do
        for v in $VARIANTS; do
            run_one "$l" "$p" "$v" &
            jobs+=($!)
            if [ "${#jobs[@]}" -ge "$PAR" ]; then
                wait "${jobs[@]}"
                jobs=()
            fi
        done
    done
done
if [ "${#jobs[@]}" -gt 0 ]; then wait "${jobs[@]}"; fi
sort -o "$OUT/summary.tsv" "$OUT/summary.tsv"
cat "$OUT/summary.tsv"
echo "SWEEP DONE $(wc -l < "$OUT/summary.tsv") runs"