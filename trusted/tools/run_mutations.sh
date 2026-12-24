#!/bin/sh
# Build the UnderDeck mutation firmware copies and print the cluster commands, or compare
# collected results against trusted/mutations/EXPECTED (multi-seed always=/sometimes= form).
#
#     sh trusted/tools/run_mutations.sh prepare        # write copies under $QD_MUT
#     sh trusted/tools/run_mutations.sh compare DIR [LEVEL]  # DIR holds qd09-<name>-s301/results.json
#                                                            # and qd09-<name>-s302/results.json;
#                                                            # LEVEL 1 uses EXPECTED_L1
#
# Each mutant runs on two two-flight evaluations on image renode-lab/underdeck:qd09-l2:
# seeds QD_SEED1 (default 301: flights 301 stuck + 302 missing) and QD_SEED2 (default 302:
# flights 302 missing + 303 stuck). A mutant is KILLED when a flight check (not
# build/native-tests) is in always (failed in both evaluations); EXPECTED lines may also
# carry class=equivalent|not_required|not_applicable.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/../.." && pwd)
MUT_DIR="$ROOT/trusted/mutations"
REF="$ROOT/reference/firmware"
STARTER="$ROOT/firmware"
IMAGE="${IMAGE:-renode-lab/underdeck:qd09-l2}"
OUT_ROOT="${QD_RUNS:-$HOME/lab-runs/qd09}"
MUT_DEST="${QD_MUT:-$OUT_ROOT/mutants}"
SEED1="${QD_SEED1:-301}"
SEED2="${QD_SEED2:-302}"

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
            label="qd09-$name-s$seed"
            echo "lab run --image $IMAGE --firmware $dest --env QUAD_SEED=$seed --cmd /workspace/scripts/entrypoint.sh --collect /workspace/output --id $label --out $OUT_ROOT/$label --cpu 2 --mem 4Gi"
        done
    done
}

compare() {
    run_root="${1:?usage: run_mutations.sh compare RUN_ROOT [LEVEL]}"
    level="${2:-${QD_LEVEL:-2}}"
    exp_file="$MUT_DIR/EXPECTED"
    [ "$level" = "1" ] && exp_file="$MUT_DIR/EXPECTED_L1"
    python3 - "$exp_file" "$run_root" "$SEED1" "$SEED2" <<'PY'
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
    cls = None
    for field in rest.split():
        key, _, val = field.partition("=")
        if key == "class":
            cls = val
            continue
        ids = set() if val in ("", "-") else set(val.split(","))
        if key == "always":
            always = ids
        elif key == "sometimes":
            sometimes = ids
    expected[name.strip()] = (always, sometimes, cls)

def find_results(name, seed):
    tag = f"qd09-{name}-s{seed}"
    for p in sorted(root.rglob("results.json")):
        if any(part == tag for part in p.parts) or \
           any(part.startswith(tag + "-") for part in p.parts):
            return p
    return None

def failed_ids(path):
    data = json.loads(path.read_text())
    return {c["id"] for c in (data.get("checks") or []) if not c.get("passed")}

FLIGHT_EXCLUDE = {"build", "native-tests"}
counts = {"KILLED": 0, "not required": 0, "equivalent": 0,
          "not applicable": 0, "SURVIVES": 0, "sometimes": 0}
ok_n = 0
failed_any = False
for name, (want_always, want_sometimes, want_cls) in expected.items():
    if want_cls == "not_applicable":
        ok_n += 1
        counts["not applicable"] += 1
        print(f"MATCH {name}: always=- sometimes=-; class=not applicable")
        continue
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
        if want_cls == "equivalent":
            cls = "equivalent"
        elif want_cls == "not_required":
            cls = "not required"
        elif flight_always:
            cls = "KILLED"
        elif actual_sometimes:
            cls = "sometimes"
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
    compare) compare "${2:-}" "${3:-${QD_LEVEL:-2}}" ;;
    *) echo "usage: $0 [prepare | compare RUN_ROOT [LEVEL]]" >&2; exit 2 ;;
esac
