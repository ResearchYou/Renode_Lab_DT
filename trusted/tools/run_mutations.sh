#!/bin/sh
# Build the VoltChain mutation firmware copies and print the cluster commands, or compare
# collected results against trusted/mutations/EXPECTED.
#
#     sh trusted/tools/run_mutations.sh                 # build /tmp/<mutant> copies, print commands
#     sh trusted/tools/run_mutations.sh build           # same
#     sh trusted/tools/run_mutations.sh compare DIR     # DIR has <run>/output/output/results.json
#     sh trusted/tools/run_mutations.sh twin [PHASE...] # predict the failed checks in the host twin
#
# The lab commands are printed, not run: nothing heavy runs on this machine. Each command uses
# the scenario image and its entrypoint. IMAGE, RUN and OUT_ROOT override the defaults.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/../.." && pwd)
MUT_DIR="$ROOT/trusted/mutations"
REF="$ROOT/reference/firmware"
IMAGE="${IMAGE:-renode-lab/bms:bms12}"
RUN="${RUN:-bms12}"
OUT_ROOT="${OUT_ROOT:-$HOME/lab-runs/$RUN}"

build() {
    for patch in "$MUT_DIR"/*.patch; do
        name=$(basename "$patch" .patch)
        dest="/tmp/$name"
        rm -rf "$dest"
        cp -r "$REF" "$dest"
        (cd "$dest" && git apply "$patch")
        echo "lab run --image $IMAGE --id $RUN-$name --out $OUT_ROOT/$name --firmware /tmp/$name --cmd /workspace/scripts/entrypoint.sh --collect /workspace/output"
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
        *(root / f"{root.name}-{name}" / sub / "results.json" for sub in ("output/output", "output")),
    ]
    for p in candidates:
        if p.is_file():
            return p
    for p in sorted(root.rglob("results.json")):
        parts = p.parts
        if any(part == name or part.endswith("-" + name) for part in parts):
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
    if data.get("void"):
        # a check that was not judged says nothing about the mutant: run it again
        print(f"VOID {name}: {(data.get('infrastructure_error') or {}).get('text')} ({p})")
        failed_any = True
        continue
    actual = {c["id"] for c in checks if c.get("passed") is False}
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

# One line per mutant and phase: "<name> <phase>: <failed ids>". JOBS limits the parallel runs,
# ONLY is a shell pattern of names.
twin() {
    [ "$#" -gt 0 ] || set -- 0
    for phase in "$@"; do
        for patch in "$MUT_DIR"/${ONLY:-*}.patch; do
            printf '%s\n%s\n' "$patch" "$phase"
        done
    done | xargs -P "${JOBS:-4}" -n 2 sh -c '
        out=$(TWIN_PATCH="$3" sh "$1" "$2" "$4" 2>&1) || true
        case "$out" in
            *": FAIL"*|*": PASS"*) ids=$(printf "%s\n" "$out" | sed -n "s/: FAIL.*//p" | paste -sd, -) ;;
            *) ids="ERROR $(printf "%s" "$out" | tail -n 1)" ;;
        esac
        echo "$(basename "$3" .patch) $4: ${ids:--}"' twin "$SCRIPT_DIR/host_twin/twin.sh" "$REF" | sort
}

case "${1:-build}" in
    build) build ;;
    compare) compare "${2:-}" ;;
    twin) shift; twin "$@" ;;
    *) echo "usage: $0 [build | compare RUN_ROOT | twin [PHASE...]]" >&2; exit 2 ;;
esac