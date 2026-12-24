#!/bin/sh
# Build the AquaLine mutation firmware copies and print the cluster commands, or compare
# collected results against trusted/mutations/EXPECTED.
#
#     sh trusted/tools/run_mutations.sh prepare        # build /tmp/<mutant> copies, print commands
#     sh trusted/tools/run_mutations.sh compare DIR    # DIR has <run>/output/output/results.json
#
# The lab commands are printed, not run: nothing heavy runs on this machine. Part A mutants
# (all patches not named short_*) apply to reference/firmware; the four Part B shortcuts
# (short_*) apply to the starter firmware/. Each command uses the scenario image, the default
# full level, and the same entrypoint command as aql12-ref.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/../.." && pwd)
MUT_DIR="$ROOT/trusted/mutations"
REF="$ROOT/reference/firmware"
STARTER="$ROOT/firmware"
IMAGE="${IMAGE:-renode-lab/aqualine:aql14}"
OUT_ROOT="${AQL14_RUNS:-$HOME/lab-runs/aql14}"

prepare() {
    for patch in "$MUT_DIR"/*.patch; do
        name=$(basename "$patch" .patch)
        case "$name" in
            short_*) base="$STARTER" ;;
            *) base="$REF" ;;
        esac
        dest="/tmp/$name"
        rm -rf "$dest"
        cp -r "$base" "$dest"
        (cd "$dest" && git apply "$patch")
        echo "lab run --image $IMAGE --cmd /workspace/scripts/entrypoint.sh --collect /workspace/output --firmware /tmp/$name --id aql12-$name --out $OUT_ROOT/aql12-$name"
    done
}

compare() {
    run_root="${1:?usage: run_mutations.sh compare RUN_ROOT}"
    python3 - "$MUT_DIR/EXPECTED" "$run_root" <<'PY'
import json
import re
import sys
from pathlib import Path

expected_path = Path(sys.argv[1])
root = Path(sys.argv[2])
expected = {}
for raw in expected_path.read_text().splitlines():
    line = raw.strip()
    if not line or line.startswith("#"):
        continue
    name, _, rest = line.partition(":")
    expected[name.strip()] = set(rest.split())

def find_results(name):
    pattern = re.compile(rf"^aql(?:12|13|14)-(?:b[123]-)?{re.escape(name)}[0-9]*$")
    found = []
    for p in root.rglob("results.json"):
        # <run>/output/output/results.json or <run>/output/results.json
        run_dir = p.parent.parent.parent if p.parent.name == "output" and p.parent.parent.name == "output" else p.parent.parent
        match = pattern.match(run_dir.name)
        if match:
            prefix = re.match(r"^aql(?:13|14)-b([123])-", run_dir.name)
            suffix = re.search(r"([0-9]+)$", run_dir.name[len("aql13-"):] if run_dir.name.startswith("aql13-") else (run_dir.name[len("aql14-"):] if run_dir.name.startswith("aql14-") else ""))
            score = int(prefix.group(1)) if prefix else 0
            found.append(((score, int(suffix.group(1)) if suffix else 0, p.stat().st_mtime), p))
    if found:
        return max(found, key=lambda item: item[0])[1]
    return None

failed_any = False
for name, want in expected.items():
    p = find_results(name)
    if p is None:
        print(f"SKIP {name}: not rerun under {root}")
        continue
    data = json.loads(p.read_text())
    checks = data.get("checks") or []
    actual = {c["id"] for c in checks if not c.get("passed")}
    if actual == want:
        print(f"OK {name}: failed {' '.join(sorted(actual)) if actual else '(none)'}")
    else:
        print(f"DIFF {name}: expected {' '.join(sorted(want)) or '(none)'}; "
              f"actual {' '.join(sorted(actual)) or '(none)'} ({p})")
        failed_any = True
sys.exit(1 if failed_any else 0)
PY
}

case "${1:-prepare}" in
    prepare|build) prepare ;;
    compare) compare "${2:-}" ;;
    *) echo "usage: $0 [prepare | compare RUN_ROOT]" >&2; exit 2 ;;
esac