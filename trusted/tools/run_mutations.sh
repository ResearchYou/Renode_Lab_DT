#!/bin/sh
# Build the UnderDeck mutation firmware copies and print the cluster commands, or compare
# collected results against trusted/mutations/EXPECTED.
#
#     sh trusted/tools/run_mutations.sh prepare        # write copies under $QD_MUT (default
#                                                      # ~/lab-runs/qd05/mutants), print commands
#     sh trusted/tools/run_mutations.sh compare DIR    # DIR has qd05-<name>/output/output/results.json
#
# The lab commands are printed, not run: nothing heavy runs on this machine. Reference
# mutants (all patches not named short_*) apply to reference/firmware; the four short_*
# starter shortcuts apply to firmware/. Destinations stay under the qd05 run tree, not /tmp.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/../.." && pwd)
MUT_DIR="$ROOT/trusted/mutations"
REF="$ROOT/reference/firmware"
STARTER="$ROOT/firmware"
IMAGE="${IMAGE:-renode-lab/underdeck:qd05}"
OUT_ROOT="${QD_RUNS:-$HOME/lab-runs/qd05}"
MUT_DEST="${QD_MUT:-$OUT_ROOT/mutants}"

prepare() {
    mkdir -p "$MUT_DEST"
    for patch in "$MUT_DIR"/*.patch; do
        name=$(basename "$patch" .patch)
        case "$name" in
            short_*) base="$STARTER" ;;
            *) base="$REF" ;;
        esac
        dest="$MUT_DEST/$name"
        rm -rf "$dest"
        cp -r "$base" "$dest"
        (cd "$dest" && git apply "$patch")
        echo "lab run --image $IMAGE --firmware $dest --env QUAD_SEED=1234 --cmd /workspace/scripts/entrypoint.sh --collect /workspace/output --id qd05-$name --out $OUT_ROOT/qd05-$name"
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
        root / ("qd05-" + name) / "output" / "output" / "results.json",
        root / ("qd05-" + name) / "output" / "results.json",
        root / name / "output" / "output" / "results.json",
        root / name / "output" / "results.json",
    ]
    for p in candidates:
        if p.is_file():
            return p
    for p in sorted(root.rglob("results.json")):
        parts = p.parts
        if any(part == name or part == "qd05-" + name for part in parts):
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
