#!/bin/sh
# Build the VoltChain mutation firmware copies and print the cluster commands, or compare
# collected results against trusted/mutations/EXPECTED.
#
#     sh trusted/tools/run_mutations.sh                 # build /tmp/<mutant> copies, print commands
#     sh trusted/tools/run_mutations.sh build           # same
#     sh trusted/tools/run_mutations.sh compare DIR     # DIR has <run>/output/output/results.json
#
# The lab commands are printed, not run: nothing heavy runs on this machine. Each command uses
# the scenario image and the same entrypoint command as bms07-rv-ref.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/../.." && pwd)
MUT_DIR="$ROOT/trusted/mutations"
REF="$ROOT/reference/firmware"
IMAGE="${IMAGE:-renode-lab/bms:bms09i}"
OUT_ROOT="${BMS09_RUNS:-$HOME/lab-runs/bms09}"

build() {
    for patch in "$MUT_DIR"/*.patch; do
        name=$(basename "$patch" .patch)
        dest="/tmp/$name"
        rm -rf "$dest"
        cp -r "$REF" "$dest"
        (cd "$dest" && git apply "$patch")
        echo "lab run --image $IMAGE --id bms09-$name --out $OUT_ROOT/$name --firmware /tmp/$name --cmd /workspace/scripts/entrypoint.sh --collect /workspace/output"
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
    always_part, _, sometimes_part = rest.partition("sometimes=")
    always_txt = always_part.split("always=", 1)[1] if "always=" in always_part else ""
    def ids(txt):
        return {x.strip() for x in txt.split(",") if x.strip() and x.strip() != "-"}
    expected[name.strip()] = (ids(always_txt), ids(sometimes_part))

def find_results(name):
    candidates = [
        root / name / "output" / "output" / "results.json",
        root / name / "output" / "results.json",
        root / ("bms09-" + name) / "output" / "output" / "results.json",
        root / ("bms09-" + name) / "output" / "results.json",
        root / ("bms08-" + name) / "output" / "output" / "results.json",
        root / ("bms08-" + name) / "output" / "results.json",
    ]
    for p in candidates:
        if p.is_file():
            return p
    for p in sorted(root.rglob("results.json")):
        parts = p.parts
        if any(part == name or part == "bms09-" + name or part == "bms08-" + name
               or part.startswith("bms08-rv-" + name) for part in parts):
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
    always, sometimes = want
    allowed = always | sometimes
    killed = bool(always & actual)
    if actual <= allowed and (always <= actual or (data.get("run") or {}).get("phase_us") is not None):
        tag = "KILLED" if killed else "SURVIVES"
        print(f"OK {name}: {tag} always={' '.join(sorted(always)) or '-'} "
              f"actual={' '.join(sorted(actual)) or '(none)'} ({p})")
    else:
        print(f"DIFF {name}: expected always={' '.join(sorted(always)) or '-'} "
              f"sometimes={' '.join(sorted(sometimes)) or '-'}; "
              f"actual {' '.join(sorted(actual)) or '(none)'} ({p})")
        failed_any = True
sys.exit(1 if failed_any else 0)
PY
}

case "${1:-build}" in
    build) build ;;
    compare) compare "${2:-}" ;;
    *) echo "usage: $0 [build | compare RUN_ROOT]" >&2; exit 2 ;;
esac