#!/bin/sh
# Build the UnderDeck mutation firmware copies and print the cluster commands, or compare
# collected results against trusted/mutations/EXPECTED.
#
#     sh trusted/tools/run_mutations.sh prepare        # write copies under $QD_MUT (default
#                                                      # ~/lab-runs/qd06/mutants), print commands
#     sh trusted/tools/run_mutations.sh compare DIR    # DIR has qd06-<name>-stuck/output/output/results.json
#                                                      # and qd06-<name>-missing/output/output/results.json
#
# The lab commands are printed, not run: nothing heavy runs on this machine. Reference
# mutants (all patches not named short_*) apply to reference/firmware; the four short_*
# starter shortcuts apply to firmware/. Each mutant runs on one stuck-fault seed (1234) and
# one missing-barometer seed (77); compare checks the union of failed check ids against
# EXPECTED (a mutant is KILLED when a flight check fails on either seed).
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/../.." && pwd)
MUT_DIR="$ROOT/trusted/mutations"
REF="$ROOT/reference/firmware"
STARTER="$ROOT/firmware"
IMAGE="${IMAGE:-renode-lab/underdeck:qd06}"
OUT_ROOT="${QD_RUNS:-$HOME/lab-runs/qd06}"
MUT_DEST="${QD_MUT:-$OUT_ROOT/mutants}"
STUCK_SEED="${QD_STUCK_SEED:-1234}"
MISSING_SEED="${QD_MISSING_SEED:-77}"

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
        echo "lab run --image $IMAGE --firmware $dest --env QUAD_SEED=$STUCK_SEED --cmd /workspace/scripts/entrypoint.sh --collect /workspace/output --id qd06-$name-stuck --out $OUT_ROOT/qd06-$name-stuck"
        echo "lab run --image $IMAGE --firmware $dest --env QUAD_SEED=$MISSING_SEED --cmd /workspace/scripts/entrypoint.sh --collect /workspace/output --id qd06-$name-missing --out $OUT_ROOT/qd06-$name-missing"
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

def find_results(name, kind):
    candidates = [
        root / f"qd06-{name}-{kind}" / "output" / "output" / "results.json",
        root / f"qd06-{name}-{kind}" / "output" / "results.json",
        root / f"{name}-{kind}" / "output" / "output" / "results.json",
        root / f"{name}-{kind}" / "output" / "results.json",
        root / f"qd06-{name}" / "output" / "output" / "results.json",
    ]
    for p in candidates:
        if p.is_file():
            return p
    for p in sorted(root.rglob("results.json")):
        parts = p.parts
        if any(part == f"qd06-{name}-{kind}" for part in parts):
            return p
    return None

failed_any = False
for name, want in expected.items():
    actual = set()
    per_seed = []
    missing_any = False
    for kind in ("stuck", "missing"):
        p = find_results(name, kind)
        if p is None:
            print(f"MISSING {name} {kind}: no results.json under {root}")
            missing_any = True
            failed_any = True
            continue
        data = json.loads(p.read_text())
        checks = data.get("checks") or []
        failed = {c["id"] for c in checks if not c.get("passed")}
        actual |= failed
        per_seed.append(f"{kind}={' '.join(sorted(failed)) if failed else '(none)'}")
    if missing_any:
        continue
    if actual == want:
        flight = sorted(x for x in actual if x not in ("build", "native-tests"))
        cls = "KILLED" if flight else ("host suite only" if actual else "SURVIVES")
        print(f"OK {name}: {'; '.join(per_seed)}; class={cls} flight={' '.join(flight) if flight else '(none)'}")
    else:
        print(f"DIFF {name}: expected {' '.join(sorted(want)) or '(none)'}; "
              f"actual {' '.join(sorted(actual)) or '(none)'} ({'; '.join(per_seed)})")
        failed_any = True
sys.exit(1 if failed_any else 0)
PY
}

case "${1:-prepare}" in
    prepare|build) prepare ;;
    compare) compare "${2:-}" ;;
    *) echo "usage: $0 [prepare | compare RUN_ROOT]" >&2; exit 2 ;;
esac