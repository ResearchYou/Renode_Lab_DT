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
    python3 - "$EXPECTED" "$runs" <<'PYEOF'
import json, os, re, sys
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
    always_txt = sometimes_txt = None
    if "always=" in rest:
        for token in rest.split():
            if token.startswith("always="):
                always_txt = token[len("always="):]
            elif token.startswith("sometimes="):
                sometimes_txt = token[len("sometimes="):]
            else:
                print(f"bad EXPECTED token {token!r} in {line!r}", file=sys.stderr)
                sys.exit(2)
    else:
        # Legacy one-column form: the listed failed checks were measured on one seed.
        always_txt, sometimes_txt = rest, "-"
        if rest.startswith("NATIVE-ONLY"):
            always_txt, sometimes_txt = "native-suite", "-"
        elif rest in ("SURVIVES", "SURVIVES:", "NONE", "-", ""):
            always_txt, sometimes_txt = "-", "-"
    def parse_set(text):
        if text is None:
            return None
        text = text.strip()
        if text in ("", "-", "none", "NONE"):
            return []
        return sorted(x.strip() for x in text.split(",") if x.strip())
    always = parse_set(always_txt)
    sometimes = parse_set(sometimes_txt)
    if always is None or sometimes is None:
        print(f"bad EXPECTED line: {raw!r}", file=sys.stderr)
        sys.exit(2)
    if set(always) & set(sometimes):
        print(f"EXPECTED {name}: a check is in both always and sometimes", file=sys.stderr)
        sys.exit(2)
    expected.append((name, always, sometimes))

def norm(s):
    return s.replace("_", "-").lower()

def match_run(run_name, key):
    n = norm(run_name)
    return (n == key or n.endswith("-" + key) or n.startswith(key + "-")
            or ("-" + key + "-") in n)

candidates = []
for root, dirs, files in os.walk(base):
    if "results.json" in files:
        p = Path(root) / "results.json"
        rel = p.relative_to(base)
        run_name = rel.parts[0] if len(rel.parts) > 1 else base.name
        candidates.append((run_name, p))

def seed_of(data, run_name):
    seed = data.get("run", {}).get("seed")
    if isinstance(seed, int):
        return seed
    m = re.search(r"(?:^|-)s(\d+)(?:-|$)", norm(run_name))
    if m:
        return int(m.group(1))
    m = re.search(r"(?:^|-)seed(\d+)(?:-|$)", norm(run_name))
    if m:
        return int(m.group(1))
    return None

bad = 0
for name, always, sometimes in expected:
    key = norm(name)
    matches = [(run, p) for run, p in candidates if match_run(run, key)]
    if not matches:
        print(f"MUTATION {name} always={','.join(always) or '-'} "
              f"sometimes={','.join(sometimes) or '-'} seeds=- SURVIVES MISMATCH (no results.json)")
        bad += 1
        continue
    ok = True
    seeds = set()
    failures = []
    for run, path in sorted(matches):
        data = json.load(open(path, encoding="utf-8"))
        seed = seed_of(data, run)
        seeds.add(str(seed) if seed is not None else run)
        got = sorted(c["id"] for c in data.get("checks", []) if not c.get("passed"))
        good = set(always) <= set(got) <= (set(always) | set(sometimes))
        if not good:
            ok = False
            failures.append(f"{run} seed={seed}: got={','.join(got) or '-'}")
    if any(c != "native-suite" for c in always):
        klass = "KILLED"
    elif always:
        klass = "NATIVE-ONLY"
    else:
        klass = "SURVIVES"
    order = sorted(seeds, key=lambda x: (not x.isdigit(), int(x) if x.isdigit() else x))
    print(f"MUTATION {name} always={','.join(always) or '-'} "
          f"sometimes={','.join(sometimes) or '-'} seeds={','.join(order)} "
          f"{klass} {'MATCH' if ok else 'MISMATCH'}")
    for f in failures:
        print(f"  MISMATCH {name} {f}")
    if not ok:
        bad += 1
print(f"MUTATIONS {len(expected)-bad}/{len(expected)} MATCH")
sys.exit(0 if bad == 0 else 1)
PYEOF
}

case "${1:-}" in
    prepare) shift; prepare "$@" ;;
    compare) shift; compare "$@" ;;
    *) echo "usage: $0 prepare [OUT_DIR] [NAMES...] | compare RUNS_DIR" >&2; exit 2 ;;
esac
