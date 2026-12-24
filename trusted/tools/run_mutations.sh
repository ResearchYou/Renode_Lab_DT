#!/usr/bin/env bash
# VanGate mutation runner (HALO style).
#
#   run_mutations.sh apply NAME DEST   prepare a mutant tree in DEST from the repository
#   run_mutations.sh run NAME LEVEL [SEED PHASE]   run one mutant inside the scenario image
#   run_mutations.sh compare DIR      compare collected run dirs against EXPECTED
#
# Patches in trusted/mutations/<name>.patch apply with -p1 to a copy of reference/firmware;
# forward_only and short_static_300 apply to a copy of the starter firmware/. `starter` and
# `reference` need no patch. EXPECTED has one `name L1|L2 FAIL: ids` row per level.
set -euo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
EXPECTED="$HERE/mutations/EXPECTED"
PATCHES="$HERE/mutations"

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
    local name="$1" dest="$2" base
    rm -rf "$dest"
    case "$name" in
        starter) cp -r "$REPO/firmware" "$dest" ;;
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

case "${1:-}" in
    apply)
        prepare "${2:?name}" "${3:?dest}"
        ;;
    run)
        NAME="${2:?name}"; LEVEL="${3:?level}"; SEED="${4:-1}"; PHASE="${5:-0}"
        DEST="/tmp/vg-mut-$NAME"
        OUT="/tmp/vg-out-$NAME-l$LEVEL"
        prepare "$NAME" "$DEST"
        rm -rf "$OUT"; mkdir -p "$OUT"
        bash /workspace/harness/harness/run_eval.sh "$DEST" "$OUT" "$SEED" "$PHASE" "$LEVEL" \
            "VG04 level=$LEVEL seed=$SEED phase_us=$PHASE replay manual" > "$OUT/run.log" 2>&1 || true
        got="$(python3 - "$OUT/results.json" <<'PY'
import json, sys
try:
    d = json.load(open(sys.argv[1]))
except Exception:
    print("NO_RESULTS"); raise SystemExit
print(" ".join(sorted(c["id"] for c in d["checks"] if not c["passed"])))
PY
)"
        want="$(expected_ids "$NAME" "L$LEVEL")"
        if [ "$got" = "${want:-none}" ] || { [ -z "$want" ] && [ "$got" = "none" ]; }; then
            echo "MUTATION $NAME L$LEVEL: expected FAIL ${want:-none} got FAIL ${got:-none} MATCH"
        else
            echo "MUTATION $NAME L$LEVEL: expected FAIL ${want:-none} got FAIL ${got:-none} MISMATCH"
        fi
        ;;
    compare)
        ROOT="${2:?run root}"
        python3 - "$EXPECTED" "$ROOT" <<'PY'
import json, re, sys
from pathlib import Path
expected = {}
for raw in Path(sys.argv[1]).read_text().splitlines():
    line = raw.strip()
    if not line or line.startswith("#"):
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
        m = re.search(r"(?:vg04-)?(?:m-)?(.+)-l([12])-p([12])$", parent.name)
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
    if key[0] in ("reference", "starter"):
        pass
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
sys.exit(1 if bad else 0)
PY
        ;;
    *)
        echo "usage: $0 apply NAME DEST | run NAME LEVEL [SEED PHASE] | compare DIR" >&2
        exit 2
        ;;
esac
