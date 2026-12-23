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
IMAGE="${IMAGE:-renode-lab/aqualine:aql11}"
OUT_ROOT="${AQL12_RUNS:-$HOME/lab-runs/aql12}"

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
    candidates = [
        root / ("aql12-" + name) / "output" / "output" / "results.json",
        root / ("aql12-" + name) / "output" / "results.json",
        root / name / "output" / "output" / "results.json",
        root / name / "output" / "results.json",
    ]
    for p in candidates:
        if p.is_file():
            return p
    for p in sorted(root.rglob("results.json")):
        parts = p.parts
        if any(part == name or part == "aql12-" + name or part.startswith("aql12-rv-" + name)
               for part in parts):
            return p
    return None

failed_any = False
for name, want in expected.items():
    p = find_results(name)
    if p is None:
        print(f"MISSING {name}: no results.json under {root}")
        failed_any = True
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