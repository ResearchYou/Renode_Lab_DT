#!/bin/sh
# Build the UnderDeck mutation firmware copies and print the cluster commands, or compare
# collected results against trusted/mutations/EXPECTED (multi-seed always=/sometimes= form).
#
#     sh trusted/tools/run_mutations.sh prepare        # write copies under $QD_MUT
#     sh trusted/tools/run_mutations.sh compare DIR    # DIR holds qd07-<name>-s301/results.json
#                                                      # and qd07-<name>-s303/results.json
#
# Each mutant runs on two two-flight evaluations on image renode-lab/underdeck:qd07: primary
# seeds QD_SEED1 (default 301: flights 301 stuck + 302 missing) and QD_SEED2 (default 303:
# flights 303 stuck + 304 missing), so four flights (two stuck, two missing) per mutant.
# A mutant is KILLED when a flight check (not build/native-tests) is in always (failed in
# both evaluations); a mutant failing a check in one evaluation only is `sometimes`.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/../.." && pwd)
MUT_DIR="$ROOT/trusted/mutations"
REF="$ROOT/reference/firmware"
STARTER="$ROOT/firmware"
IMAGE="${IMAGE:-renode-lab/underdeck:qd07}"
OUT_ROOT="${QD_RUNS:-$HOME/lab-runs/qd07}"
MUT_DEST="${QD_MUT:-$OUT_ROOT/mutants}"
SEED1="${QD_SEED1:-301}"
SEED2="${QD_SEED2:-303}"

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
        for seed in "$SEED1" "$SEED2"; do
            label="qd07-$name-s$seed"
            echo "lab run --image $IMAGE --firmware $dest --env QUAD_SEED=$seed --cmd /workspace/scripts/entrypoint.sh --collect /workspace/output --id $label --out $OUT_ROOT/$label --cpu 2 --mem 3Gi"
        done
    done
}

compare() {
    run_root="${1:?usage: run_mutations.sh compare RUN_ROOT}"
    python3 - "$MUT_DIR/EXPECTED" "$run_root" "$SEED1" "$SEED2" <<'PY'
import json
import sys
from pathlib import Path

expected_path = Path(sys.argv[1])
root = Path(sys.argv[2])
seed1, seed2 = sys.argv[3], sys.argv[4]
expected = {}
for raw in expected_path.read_text().splitlines():
    line = raw.strip()
    if not line or line.startswith("#"):
        continue
    name, _, rest = line.partition(":")
    always = set()
    sometimes = set()
    for field in rest.split():
        key, _, val = field.partition("=")
        ids = set() if val in ("", "-") else set(val.split(","))
        if key == "always":
            always = ids
        elif key == "sometimes":
            sometimes = ids
    expected[name.strip()] = (always, sometimes)

def find_results(name, seed):
    tag = f"qd07-{name}-s{seed}"
    for p in sorted(root.rglob("results.json")):
        if any(part == tag for part in p.parts) or \
           any(part.startswith(tag + "-") for part in p.parts):
            return p
    return None

def failed_ids(path):
    data = json.loads(path.read_text())
    return {c["id"] for c in (data.get("checks") or []) if not c.get("passed")}

FLIGHT_EXCLUDE = {"build", "native-tests"}
counts = {"KILLED": 0, "sometimes": 0, "SURVIVES": 0, "host-suite-only": 0}
ok_n = 0
failed_any = False
for name, (want_always, want_sometimes) in expected.items():
    ev = {}
    missing = False
    for seed in (seed1, seed2):
        p = find_results(name, seed)
        if p is None:
            print(f"MISSING {name} s{seed}: no results.json under {root}")
            missing = True
            failed_any = True
            continue
        ev[seed] = failed_ids(p)
    if missing:
        continue
    sets = list(ev.values())
    actual_always = set.intersection(*sets)
    actual_sometimes = set.union(*sets) - actual_always
    if actual_always == want_always and actual_sometimes == want_sometimes:
        ok_n += 1
        flight_always = sorted(actual_always - FLIGHT_EXCLUDE)
        if flight_always:
            cls = "KILLED"
        elif actual_sometimes:
            cls = "sometimes"
        elif actual_always:
            cls = "host-suite-only"
        else:
            cls = "SURVIVES"
        counts[cls] += 1
        print(f"MATCH {name}: always={' '.join(sorted(actual_always)) or '-'} "
              f"sometimes={' '.join(sorted(actual_sometimes)) or '-'}; class={cls}")
    else:
        print(f"DIFF {name}: expected always={' '.join(sorted(want_always)) or '-'} "
              f"sometimes={' '.join(sorted(want_sometimes)) or '-'}; actual "
              f"always={' '.join(sorted(actual_always)) or '-'} "
              f"sometimes={' '.join(sorted(actual_sometimes)) or '-'}")
        failed_any = True
print(f"MATCH {ok_n}/{len(expected)}")
print("CLASSES " + " ".join(f"{k}={v}" for k, v in counts.items()))
sys.exit(1 if failed_any else 0)
PY
}

case "${1:-prepare}" in
    prepare|build) prepare ;;
    compare) compare "${2:-}" ;;
    *) echo "usage: $0 [prepare | compare RUN_ROOT]" >&2; exit 2 ;;
esac
