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
PATCHES="$HERE/mutations"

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

apply_patch() { # patch_file root
python3 - "$1" "$2" <<'PY'
import re, sys
from pathlib import Path

patch = Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace")
root = Path(sys.argv[2])
hunks = {}; old_path = None
lines = patch.splitlines(keepends=True); i = 0
while i < len(lines):
    line = lines[i]
    if line.startswith("--- "):
        old_path = line[4:].split("\t")[0].strip(); hunks.setdefault(old_path, []); i += 1; continue
    if line.startswith("+++ "):
        i += 1; continue
    m = re.match(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
    if m:
        start = int(m.group(1)); old = []; new = []; i += 1
        while i < len(lines) and not lines[i].startswith(("@@ ", "--- ", "+++ ")):
            h = lines[i]
            if h.startswith("\\"):
                if old and old[-1].endswith("\n"): old[-1] = old[-1][:-1]
                if new and new[-1].endswith("\n"): new[-1] = new[-1][:-1]
                i += 1; continue
            tag, body = h[:1], h[1:]
            if tag in (" ", "-"): old.append(body)
            if tag in (" ", "+"): new.append(body)
            i += 1
        hunks[old_path].append((start, old, new)); continue
    i += 1
for old_path, hs in hunks.items():
    rel = old_path[2:] if old_path.startswith(("a/", "b/")) else old_path
    p = root / rel
    if not p.is_file(): sys.exit(f"patch: no file {rel}")
    src = p.read_text(encoding="utf-8").splitlines(keepends=True); out = []; cur = 0
    for start, old, new in sorted(hs, key=lambda h: h[0]):
        pos = start - 1
        if src[pos:pos + len(old)] != old: sys.exit(f"patch mismatch in {rel} at {start}")
        out.extend(src[cur:pos]); out.extend(new); cur = pos + len(old)
    out.extend(src[cur:]); p.write_text("".join(out), encoding="utf-8")
PY
}

for name in "${names[@]}"; do
    case "$name" in
        starter) cp -r "$R/firmware" "$W/src-$name" ;;
        reference) cp -r "$R/reference/firmware" "$W/src-$name" ;;
        starter_no_lock|starter_no_cal|persona_min)
            cp -r "$R/firmware" "$W/src-$name"
            apply_patch "$PATCHES/$name.patch" "$W/src-$name" ;;
        *)
            cp -r "$R/reference/firmware" "$W/src-$name"
            apply_patch "$PATCHES/$name.patch" "$W/src-$name" ;;
    esac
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