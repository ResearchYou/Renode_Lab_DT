#!/bin/sh
# Compare collected results.json files against tests/mutations/EXPECTED.
#
#   sh tests/mutations/run_mutations.sh compare ~/lab-runs/yk11
#
# Prints "OK <mutant> ..." when the failed check ids in the mutant's collected
# results.json equal EXPECTED, or "DIFF <mutant> ..." otherwise.
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
expected_file="$script_dir/EXPECTED"

if [ "$#" -ne 2 ] || [ "$1" != "compare" ]; then
    echo "usage: sh $0 compare <lab-runs-dir>" >&2
    exit 2
fi

base=$2
if [ ! -d "$base" ]; then
    echo "not a directory: $base" >&2
    exit 2
fi

python3 - "$expected_file" "$base" <<'PY'
import json
import os
import sys

expected_file, base = sys.argv[1], sys.argv[2]

expected = []
for raw in open(expected_file, encoding="utf-8"):
    line = raw.split("#", 1)[0].strip()
    if not line:
        continue
    name, ids = line.split(None, 1)
    ids = [] if ids.strip() in ("", "-", "NONE") else [x.strip() for x in ids.split(",") if x.strip()]
    expected.append((name, sorted(ids)))

# Locate collected results.json for each mutant.  A run directory is matched
# when its name contains the mutant name with either '_' or '-'.
candidates = {}
for root, dirs, files in os.walk(base):
    if "results.json" in files:
        rel = os.path.relpath(root, base)
        run_dir = rel.split(os.sep)[0] if rel != "." else os.path.basename(os.path.abspath(base))
        candidates.setdefault(run_dir, []).append(os.path.join(root, "results.json"))

def find_results(mutant):
    key = mutant.replace("_", "-")
    matches = []
    for run_dir, paths in candidates.items():
        norm = run_dir.replace("_", "-")
        if key in norm:
            for p in paths:
                matches.append(p)
    if not matches:
        return None
    matches.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    return matches[0]

all_ok = True
for mutant, want in expected:
    path = find_results(mutant)
    if path is None:
        print(f"DIFF {mutant} expected={','.join(want) or '-'} got=<no results.json>")
        all_ok = False
        continue
    try:
        data = json.load(open(path, encoding="utf-8"))
        got = sorted(c["id"] for c in data.get("checks", []) if not c.get("passed"))
    except Exception as exc:  # noqa: BLE001
        print(f"DIFF {mutant} expected={','.join(want) or '-'} got=<error: {exc}>")
        all_ok = False
        continue
    if got == want:
        print(f"OK {mutant} failed={','.join(got) or '-'}")
    else:
        print(f"DIFF {mutant} expected={','.join(want) or '-'} got={','.join(got) or '-'}")
        all_ok = False

sys.exit(0 if all_ok else 1)
PY
