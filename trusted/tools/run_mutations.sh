#!/bin/sh
# Build the AquaLine mutation firmware copies and print the cluster commands, or compare
# collected results against trusted/mutations/EXPECTED.
#
#     sh trusted/tools/run_mutations.sh prepare        # build /tmp/aqualine-mutants/<mutant> copies, print commands
#     sh trusted/tools/run_mutations.sh compare DIR    # DIR has <run>/output/output/results.json
#
# RUN_TAG (default aql16) names the runs: <tag>-p<phase>-<mutant>. IMAGE and OUT_ROOT follow from it.
# PHASES (default "0 83 149 211") is what prepare prints. A void run (the platform failed) is
# reported as missing: it says nothing about the mutant.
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
RUN_TAG="${RUN_TAG:-aql16}"
IMAGE="${IMAGE:-renode-lab/aqualine:$RUN_TAG}"
OUT_ROOT="${OUT_ROOT:-$HOME/lab-runs/$RUN_TAG}"
PHASES="${PHASES:-0 83 149 211}"

prepare() {
    for patch in "$MUT_DIR"/*.patch; do
        name=$(basename "$patch" .patch)
        case "$name" in
            short_*) base="$STARTER" ;;
            *) base="$REF" ;;
        esac
        dest="/tmp/aqualine-mutants/$name"
        rm -rf "$dest"
        mkdir -p "$(dirname "$dest")"
        cp -r "$base" "$dest"
        (cd "$dest" && git apply "$patch")
        for phase in $PHASES; do
            run="$RUN_TAG-p$phase-$name"
            echo "lab run --image $IMAGE --cmd /workspace/scripts/entrypoint.sh --collect /workspace/output --firmware $dest --env AQL_PHASE_MS=$phase --id $run --out $OUT_ROOT/$run"
        done
    done
}

compare() {
    run_root="${1:?usage: run_mutations.sh compare RUN_ROOT}"
    python3 - "$MUT_DIR/EXPECTED" "$run_root" "$RUN_TAG" <<'PYCMP'
import json
import re
import sys
from pathlib import Path

expected_path = Path(sys.argv[1])
root = Path(sys.argv[2])
expected = {}
for raw in expected_path.read_text().splitlines():
    line = raw.split("#", 1)[0].strip()
    if not line:
        continue
    if ":" not in line:
        raise SystemExit(f"bad EXPECTED line: {raw!r}")
    name, _, rest = line.partition(":")
    name = name.strip()
    try:
        always_txt = next(t for t in rest.split() if t.startswith("always="))[7:]
        sometimes_txt = next(t for t in rest.split() if t.startswith("sometimes="))[10:]
    except StopIteration:
        raise SystemExit(f"bad EXPECTED line (need always= and sometimes=): {raw!r}")
    def parse_ids(txt):
        txt = txt.strip()
        if txt in ("", "-", "none"):
            return set()
        return {x.strip() for x in txt.split(",") if x.strip()}
    always, sometimes = parse_ids(always_txt), parse_ids(sometimes_txt)
    if always & sometimes:
        raise SystemExit(f"EXPECTED {name}: check in both always and sometimes")
    expected[name] = (always, sometimes)

runs = {}
pattern = re.compile(rf"^{re.escape(sys.argv[3])}-p(\d+)-(.+)$")
for path in root.rglob("results.json"):
    if path.parent.name == "output" and path.parent.parent.name == "output":
        run_dir = path.parent.parent.parent
    else:
        run_dir = path.parent.parent
    match = pattern.match(run_dir.name)
    if not match:
        continue
    phase, mutant = int(match.group(1)), match.group(2)
    if json.loads(path.read_text()).get("void"):
        print(f"VOID {run_dir.name}: run it again")
        continue
    if mutant in expected:
        runs.setdefault(mutant, {})[phase] = path

PHASES = {0, 83, 149, 211}
failed_any = False
killed = sometimes_count = survived = 0
for name, (want_always, want_sometimes) in expected.items():
    per_phase = runs.get(name, {})
    missing = sorted(PHASES - set(per_phase))
    if missing:
        print(f"MISSING {name}: phases {missing} have no results.json")
        failed_any = True
        continue
    ok = True
    for phase in sorted(PHASES):
        data = json.loads(per_phase[phase].read_text())
        actual = {c["id"] for c in (data.get("checks") or []) if c.get("passed") is False}
        if not want_always <= actual:
            ok = False
            print(f"  MISMATCH {name} phase {phase}: expected always {sorted(want_always)}; got {sorted(actual)}")
        if not actual <= (want_always | want_sometimes):
            ok = False
            print(f"  MISMATCH {name} phase {phase}: unexpected failed {sorted(actual - (want_always | want_sometimes))}")
    always_txt = ",".join(sorted(want_always)) or "-"
    sometimes_txt = ",".join(sorted(want_sometimes)) or "-"
    klass = "KILLED" if want_always else "SURVIVED"
    if want_sometimes:
        sometimes_count += 1
    if want_always:
        killed += 1
    else:
        survived += 1
    print(f"MUTATION {name} always={always_txt} sometimes={sometimes_txt} phases=0,83,149,211 {klass} {'MATCH' if ok else 'MISMATCH'}")
    if not ok:
        failed_any = True
print(f"MUTATIONS {len(expected)} lines; KILLED={killed} SOMETIMES={sometimes_count} SURVIVED={survived}; "
      f"{'ALL MATCH' if not failed_any else 'MISMATCH'}")
sys.exit(1 if failed_any else 0)
PYCMP
}

case "${1:-prepare}" in
    prepare|build) prepare ;;
    compare) compare "${2:-}" ;;
    *) echo "usage: $0 [prepare | compare RUN_ROOT]" >&2; exit 2 ;;
esac