#!/usr/bin/env bash
# VanGate mutation runner (HALO style).
#
#   run_mutations.sh apply NAME DEST [LEVEL]   prepare a mutant tree in DEST
#   run_mutations.sh run NAME LEVEL [SEED PHASE]   run one mutant inside the scenario image
#   run_mutations.sh batch LEVEL SEED PHASE NAME...
#       inside one scenario-image container: for each named mutant replace /workspace/firmware
#       with the prepared tree, run the normal entrypoint with VG_SEED/GW_PHASE_US, keep the
#       row's results.json under /workspace/output/rows/ and append one line per row (name,
#       level, seed, phase, failing check ids, seconds) to /workspace/output/matrix.tsv.
#       Rows already present in the table are skipped, so a batch can be resumed.
#   run_mutations.sh compare DIR      compare collected run dirs against EXPECTED
#   run_mutations.sh matrix TABLE     print verdicts (all pairs mostly failing?) from a table
#
# Patches in trusted/mutations/<name>.patch apply with -p1 to a copy of reference/firmware;
# forward_only and short_static_300 apply to a copy of the starter firmware/. `starter` and
# `reference` need no patch. EXPECTED has one `name L1|L2 FAIL: ids` row per level, or
# `name L1: not applicable (level 2 only)` for a mutant that is not a level-1 mutant.
#
# Batch mode needs the repository files (reference/firmware, firmware, firmware-l1 and
# trusted/mutations) available inside the container, e.g. uploaded as a staging tree under
# /workspace/firmware and copied to /tmp/vg-batch; VG_REPO=/tmp/vg-batch selects it.
set -euo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"
REPO="${VG_REPO:-$(cd "$HERE/.." && pwd)}"
EXPECTED="${VG_EXPECTED:-$HERE/mutations/EXPECTED}"
PATCHES="${VG_PATCHES:-$HERE/mutations}"
HARNESS_DIR="${VG_HARNESS:-/workspace/harness}"

apply_patch() {
    python3 - "$1" "$2" <<'PY'
import re, sys
from pathlib import Path
root = Path(sys.argv[1])
text = Path(sys.argv[2]).read_text(encoding="utf-8", errors="replace")
files = {}
old_path = None
lines = text.splitlines(keepends=True)
i = 0
while i < len(lines):
    line = lines[i]
    if line.startswith("--- "):
        old_path = line[4:].split("\t")[0].strip()
        files.setdefault(old_path, [])
        i += 1
        continue
    if line.startswith("+++ "):
        i += 1
        continue
    m = re.match(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
    if m:
        start = int(m.group(1))
        old, new = [], []
        i += 1
        while i < len(lines) and not lines[i].startswith(("@@ ", "--- ", "+++ ")):
            h = lines[i]
            if h.startswith("\\"):
                if old and old[-1].endswith("\n"): old[-1] = old[-1][:-1]
                if new and new[-1].endswith("\n"): new[-1] = new[-1][:-1]
                i += 1
                continue
            tag, body = h[:1], h[1:]
            if tag in (" ", "-"): old.append(body)
            if tag in (" ", "+"): new.append(body)
            i += 1
        files[old_path].append((start, old, new))
        continue
    i += 1
for old_path, hunks in files.items():
    rel = old_path[2:] if old_path.startswith(("a/", "b/")) else old_path
    p = root / rel
    if not p.is_file():
        sys.exit(f"patch: no file {rel}")
    src = p.read_text(encoding="utf-8").splitlines(keepends=True)
    out, cur = [], 0
    for start, old, new in sorted(hunks, key=lambda h: h[0]):
        pos = start - 1
        if src[pos:pos + len(old)] != old:
            sys.exit(f"patch: hunk mismatch in {rel} at line {start}")
        out.extend(src[cur:pos])
        out.extend(new)
        cur = pos + len(old)
    out.extend(src[cur:])
    p.write_text("".join(out), encoding="utf-8")
PY
}

prepare() {
    local name="$1" dest="$2" level="${3:-2}" base
    rm -rf "$dest"
    case "$name" in
        starter)
            if [ "$level" = "1" ] && [ -d "$REPO/firmware-l1" ]; then
                cp -r "$REPO/firmware-l1" "$dest"
            else
                cp -r "$REPO/firmware" "$dest"
            fi
            ;;
        reference) cp -r "$REPO/reference/firmware" "$dest" ;;
        forward_only|short_static_300) base="$REPO/firmware" ;;
        *) base="$REPO/reference/firmware" ;;
    esac
    if [ "$name" != "starter" ] && [ "$name" != "reference" ]; then
        [ -s "$PATCHES/$name.patch" ] || { echo "no patch $PATCHES/$name.patch" >&2; exit 2; }
        cp -r "$base" "$dest"
        apply_patch "$dest" "$PATCHES/$name.patch"
    fi
}

expected_ids() {
    awk -v n="$1" -v l="$2" '$1==n && $2==l && $3=="FAIL:" { for (i=4;i<=NF;i++) if ($i!="none") ids=ids " " $i; sub(/^ /,"",ids); print ids }' "$EXPECTED"
}

failing_ids() {
    python3 - "$1" <<'PY'
import json, sys
try:
    d = json.load(open(sys.argv[1]))
except Exception:
    print("NO_RESULTS"); raise SystemExit
print(" ".join(sorted(c["id"] for c in d["checks"] if not c["passed"])) or "none")
PY
}

case "${1:-}" in
    apply)
        prepare "${2:?name}" "${3:?dest}" "${4:-2}"
        ;;
    run)
        NAME="${2:?name}"; LEVEL="${3:?level}"; SEED="${4:-1}"; PHASE="${5:-0}"
        DEST="/tmp/vg-mut-$NAME"
        OUT="/tmp/vg-out-$NAME-l$LEVEL"
        prepare "$NAME" "$DEST" "$LEVEL"
        rm -rf "$OUT"; mkdir -p "$OUT"
        bash "$HARNESS_DIR/harness/run_eval.sh" "$DEST" "$OUT" "$SEED" "$PHASE" "$LEVEL" \
            "VG04 level=$LEVEL seed=$SEED phase_us=$PHASE replay manual" > "$OUT/run.log" 2>&1 || true
        got="$(failing_ids "$OUT/results.json")"
        want="$(expected_ids "$NAME" "L$LEVEL")"
        if [ "$got" = "${want:-none}" ] || { [ -z "$want" ] && [ "$got" = "none" ]; }; then
            echo "MUTATION $NAME L$LEVEL: expected FAIL ${want:-none} got FAIL ${got:-none} MATCH"
        else
            echo "MUTATION $NAME L$LEVEL: expected FAIL ${want:-none} got FAIL ${got:-none} MISMATCH"
        fi
        ;;
    batch)
        LEVEL="${2:?level}"; SEED="${3:?seed}"; PHASE="${4:?phase}"; shift 4
        [ "$#" -gt 0 ] || { echo "batch needs at least one mutant name" >&2; exit 2; }
        OUT="/workspace/output"
        mkdir -p "$OUT/rows"
        TABLE="$OUT/matrix.tsv"
        [ -f "$TABLE" ] || printf 'name\tlevel\tseed\tphase\tfailing\tseconds\n' > "$TABLE"
        for NAME in "$@"; do
            if awk -F'\t' -v n="$NAME" -v l="$LEVEL" -v s="$SEED" -v p="$PHASE" \
                 'NR>1 && $1==n && $2==l && $3==s && $4==p {found=1} END {exit !found}' "$TABLE"; then
                echo "SKIP $NAME L$LEVEL seed=$SEED phase=$PHASE (already in table)"
                continue
            fi
            DEST="/tmp/vg-mut-$NAME"
            prepare "$NAME" "$DEST" "$LEVEL"
            # Replace the participant firmware tree the entrypoint builds.
            find /workspace/firmware -mindepth 1 -maxdepth 1 -exec rm -rf {} +
            cp -r "$DEST/." /workspace/firmware/
            ROW="$OUT/rows/$NAME-l$LEVEL-s$SEED-ph$PHASE"
            rm -rf "$ROW"; mkdir -p "$ROW"
            T0="$(date +%s.%N)"
            VG_REUSE_BUILD=1 VG_SEED="$SEED" GW_PHASE_US="$PHASE" \
                bash /workspace/scripts/entrypoint.sh > "$ROW/run.log" 2>&1 || true
            T1="$(date +%s.%N)"
            cp "$OUT/results.json" "$ROW/results.json" 2>/dev/null || true
            cp "$OUT/report.html" "$ROW/report.html" 2>/dev/null || true
            GOT="$(failing_ids "$ROW/results.json")"
            SECS="$(python3 -c "print(f'{$T1 - $T0:.1f}')")"
            printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$NAME" "$LEVEL" "$SEED" "$PHASE" "$GOT" "$SECS" >> "$TABLE"
            echo "ROW $NAME L$LEVEL seed=$SEED phase=$PHASE failing=$GOT seconds=$SECS"
        done
        ;;
    compare)
        ROOT="${2:?run root}"
        python3 - "$EXPECTED" "$ROOT" <<'PY'
import json, re, sys
from pathlib import Path
expected = {}
na = set()
for raw in Path(sys.argv[1]).read_text().splitlines():
    line = raw.strip()
    if not line or line.startswith("#"):
        continue
    m = re.match(r"(\S+)\s+(L[12]):\s*not applicable", line)
    if m:
        na.add((m.group(1), m.group(2)))
        continue
    m = re.match(r"(\S+)\s+(L[12])\s+FAIL:\s*(.*)", line)
    if not m:
        continue
    name, level, rest = m.groups()
    expected[(name, level)] = set(x for x in rest.split() if x != "none")
root = Path(sys.argv[2])
rows = {}
for p in root.rglob("results.json"):
    m = None
    for parent in p.parents:
        m = re.search(r"(?:vg0[45]-)?(?:m-)?(.+)-l([12])-p([123])$", parent.name)
        if m:
            break
    if not m:
        continue
    name, level, pair = m.group(1), "L" + m.group(2), m.group(3)
    try:
        d = json.loads(p.read_text())
    except Exception:
        continue
    rows.setdefault((name, level), {})[pair] = (set(c["id"] for c in d["checks"] if not c["passed"]), p)
bad = 0
for key, want in expected.items():
    got_pairs = rows.get(key, {})
    if not got_pairs:
        print(f"SKIP {key[0]} {key[1]}: no results")
        continue
    for pair, (got, p) in sorted(got_pairs.items()):
        if got == want:
            print(f"OK {key[0]} {key[1]} pair{pair}: failed {' '.join(sorted(got)) or '(none)'}")
        else:
            print(f"DIFF {key[0]} {key[1]} pair{pair}: expected {sorted(want) or '(none)'} got {sorted(got) or '(none)'} ({p})")
            bad += 1
for key in sorted(na):
    if key in rows:
        print(f"NA {key[0]} {key[1]}: not applicable (level 2 only)")
sys.exit(1 if bad else 0)
PY
        ;;
    matrix)
        TABLE="${2:?matrix table}"
        python3 - "$TABLE" <<'PY'
import sys
from collections import defaultdict
from pathlib import Path
rows = defaultdict(dict)
header = None
for line in Path(sys.argv[1]).read_text().splitlines():
    parts = line.split("\t")
    if header is None:
        header = parts
        continue
    if len(parts) < 6:
        continue
    name, level, seed, phase, failing, secs = parts[:6]
    failed = set() if failing in ("none", "NO_RESULTS", "") else set(failing.split())
    rows[(name, level)][(seed, phase)] = failed
pairs = sorted({p for d in rows.values() for p in d})
print("name\tlevel\tverdict\tall_pairs\tsometimes\trun_check")
for (name, level), d in sorted(rows.items()):
    verdict = set.intersection(*d.values()) if d and len(d) == len(pairs) else set()
    union = set.union(*d.values()) if d else set()
    sometimes = sorted(union - verdict)
    run_check = bool(verdict - {"native-tests"})
    if not d or len(d) < len(pairs):
        v = "INCOMPLETE"
    elif verdict:
        v = "KILLED" if run_check else "NATIVE-ONLY"
    else:
        v = "SURVIVED"
    print(f"{name}\t{level}\t{v}\t{len(d)}/{len(pairs)}\t{' '.join(sometimes) or '-'}\t{'yes' if run_check else 'no'}")
PY
        ;;
    *)
        echo "usage: $0 apply NAME DEST [LEVEL] | run NAME LEVEL [SEED PHASE] | batch LEVEL SEED PHASE NAME... | compare DIR | matrix TABLE" >&2
        exit 2
        ;;
esac