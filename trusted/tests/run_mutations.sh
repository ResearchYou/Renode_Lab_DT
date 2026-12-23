#!/usr/bin/env bash
# PressGuard mutation matrix (ps09).
#
#   trusted/tests/run_mutations.sh prepare [OUT_DIR] [NAMES...]
#       writes one firmware tree per mutant (OUT_DIR default /tmp/ps09-mut); each tree is
#       directly usable as `lab run --firmware OUT_DIR/<name>`.
#   trusted/tests/run_mutations.sh compare RUNS_DIR
#       compares the failed check ids in RUNS_DIR/<run>/output/output/results.json (or any
#       results.json under RUNS_DIR whose path names the mutant) with EXPECTED and prints one
#       MUTATION line per mutant with MATCH or MISMATCH; exits 1 on a mismatch.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
MUT="$HERE/mutations"
EXPECTED="$MUT/EXPECTED"

apply_patch_file() { # tree patchfile
    python3 "$HERE/apply_patch.py" "$2" "$1"
}

prepare() {
    local out="${1:-/tmp/ps09-mut}"
    shift || true
    mkdir -p "$out"
    local names=()
    if [ "$#" -gt 0 ]; then
        names=("$@")
    else
        for p in "$MUT"/*.patch; do
            names+=("$(basename "$p" .patch)")
        done
    fi
    for name in "${names[@]}"; do
        local patch="$MUT/$name.patch"
        [ -s "$patch" ] || { echo "run_mutations.sh: no patch $patch" >&2; exit 2; }
        local tree="$out/$name"
        rm -rf "$tree"
        if [[ "$name" == short_* ]]; then
            cp -r "$ROOT/firmware" "$tree"
        else
            cp -r "$ROOT/reference/firmware" "$tree"
        fi
        python3 - "$patch" "$tree" "$HERE/apply_patch.py" <<'PY'
import subprocess, sys
from pathlib import Path
patch, tree, apply = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
text = patch.read_text()
text = text.replace("a/reference/firmware/", "a/").replace("b/reference/firmware/", "b/")
text = text.replace("a/firmware/", "a/").replace("b/firmware/", "b/")
tmp = Path(tree).parent / (".apply-" + Path(tree).name + ".patch")
tmp.write_text(text)
rc = subprocess.call([sys.executable, apply, str(tmp), str(tree)])
tmp.unlink()
sys.exit(rc)
PY
        echo "PREPARE $name $tree"
    done
}

compare() {
    local runs="${1:-}"
    [ -n "$runs" ] && [ -d "$runs" ] || { echo "usage: $0 compare RUNS_DIR" >&2; exit 2; }
    [ -s "$EXPECTED" ] || { echo "run_mutations.sh: no $EXPECTED" >&2; exit 2; }
    python3 - "$EXPECTED" "$runs" <<'PY'
import json, os, sys
from pathlib import Path
exp_path, base = Path(sys.argv[1]), Path(sys.argv[2])
expected = []
for raw in exp_path.read_text().splitlines():
    line = raw.split("#", 1)[0].strip()
    if not line:
        continue
    if ":" not in line:
        print(f"bad EXPECTED line: {raw!r}", file=sys.stderr)
        sys.exit(2)
    name, rest = line.split(":", 1)
    name, rest = name.strip(), rest.strip()
    if rest.startswith("NATIVE-ONLY"):
        want = ["native-suite"]
        note = rest
    elif rest in ("SURVIVES", "SURVIVES:", "NONE", "-", ""):
        want = []
        note = rest
    else:
        want = sorted(x.strip() for x in rest.split(",") if x.strip())
        note = rest
    expected.append((name, want, note))

candidates = {}
for root, dirs, files in os.walk(base):
    if "results.json" in files:
        rel = os.path.relpath(root, base)
        run_dir = rel.split(os.sep)[0] if rel != "." else os.path.basename(os.path.abspath(base))
        candidates.setdefault(run_dir, []).append(os.path.join(root, "results.json"))

def find_results(name):
    key = name.replace("_", "-")
    norm_base = os.path.basename(os.path.abspath(base)).replace("_", "-")
    matches = []
    for run_dir, paths in candidates.items():
        if norm_base in run_dir.replace("_", "-") and len(candidates) == 1:
            matches.extend(paths)
        norm = run_dir.replace("_", "-")
        if norm == key or norm.endswith("-" + key) or norm.startswith(key + "-") or ("-"+key+"-") in norm:
            matches.extend(paths)
    if not matches:
        return None
    matches.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    return matches[0]

bad = 0
for name, want, note in expected:
    path = find_results(name)
    if path is None:
        print(f"MUTATION {name} expected={','.join(want) or '-'} got=<no results.json> MISMATCH")
        bad += 1
        continue
    data = json.load(open(path, encoding="utf-8"))
    got = sorted(c["id"] for c in data.get("checks", []) if not c.get("passed"))
    ok = got == want
    print(f"MUTATION {name} expected={','.join(want) or '-'} got={','.join(got) or '-'} {'MATCH' if ok else 'MISMATCH'}")
    if not ok:
        bad += 1
print(f"MUTATIONS {len(expected)-bad}/{len(expected)} MATCH")
sys.exit(0 if bad == 0 else 1)
PY
}

case "${1:-}" in
    prepare) shift; prepare "$@" ;;
    compare) shift; compare "$@" ;;
    *) echo "usage: $0 prepare [OUT_DIR] [NAMES...] | compare RUNS_DIR" >&2; exit 2 ;;
esac
