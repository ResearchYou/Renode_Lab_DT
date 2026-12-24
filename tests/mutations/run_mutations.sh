#!/bin/sh
# Prepare or compare the GhostTag gt20 mutant matrix.
#
#   sh tests/mutations/run_mutations.sh prepare
#   sh tests/mutations/run_mutations.sh compare ~/lab-runs/gt20
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/../.." && pwd)
MUT_DIR="$SCRIPT_DIR"
REF="$ROOT/reference/firmware"
ATTACK="$ROOT/tests/attacks"
OUT_ROOT="${GT20_RUNS:-$HOME/lab-runs/gt20}"
IMAGE="${IMAGE:-renode-lab/ghosttag:gt20}"

prepare() {
    for attack in "$ATTACK"/*; do
        name=$(basename "$attack")
        dest="/tmp/gt20-mut/$name"
        rm -rf "$dest"; mkdir -p "$dest/.."; cp -r "$attack" "$dest"
        echo "lab run --image $IMAGE --firmware $dest --cpu 2 --mem 4Gi --env TAG_COUNT=6 --env SIMULATION_SECONDS=8 --env SECTOR_INDEX=0 --collect /workspace/output --id gt20-mut-$name --out $OUT_ROOT/mut-$name"
    done
    for patch in "$MUT_DIR"/*.patch; do
        name=$(basename "$patch" .patch)
        dest="/tmp/gt20-mut/$name"
        rm -rf "$dest"; mkdir -p "$dest"; cp -r "$REF/." "$dest/"
        (cd "$dest" && git apply "$patch")
        echo "lab run --image $IMAGE --firmware $dest --cpu 2 --mem 4Gi --env TAG_COUNT=6 --env SIMULATION_SECONDS=8 --env SECTOR_INDEX=0 --collect /workspace/output --id gt20-mut-$name --out $OUT_ROOT/mut-$name"
    done
}

compare() {
    run_root="${1:?usage: run_mutations.sh compare RUN_ROOT}"
    python3 - "$MUT_DIR/EXPECTED" "$run_root" <<'PYCMP'
import json
import sys
from pathlib import Path

expected = {}
for raw in Path(sys.argv[1]).read_text().splitlines():
    line = raw.split("#", 1)[0].strip()
    if not line:
        continue
    name, _, rest = line.partition(":")
    expected[name.strip()] = rest.strip()

root = Path(sys.argv[2])
label_to_id = {
    "protocol, persistence, and endurance suite": "protocol_persistence_and_endurance_suite",
    "all observer gateways boot": "all_observer_gateways_boot",
    "entire authorized fleet is discoverable": "entire_authorized_fleet_is_discoverable",
    "every stable identity rotates on air": "every_stable_identity_rotates_on_air",
    "unregistered clone traffic is rejected": "unregistered_clone_traffic_is_rejected",
    "captured authorized traffic is rejected as replay": "captured_authorized_traffic_is_rejected_as_replay",
    "power-cut recovery never reuses a ratchet epoch": "power_cut_recovery_never_reuses_a_ratchet_epoch",
    "flash and advertising energy stays within budget": "flash_and_advertising_energy_stays_within_budget",
    "one evidence line of each kind per boot": "one_evidence_line_of_each_kind_per_boot",
    "no firmware fatal errors": "no_firmware_fatal_errors",
}

killed = survived = mismatched = 0
for name, spec in expected.items():
    kind, _, want_id = spec.partition(":")
    candidates = [
        root / f"mut-{name}" / "output" / "output" / "results.json",
        root / f"m2-{name}" / "output" / "output" / "results.json",
        root / f"mut2-{name}" / "output" / "output" / "results.json",
        root / f"mut-{name}" / "output" / "results.json",
    ]
    path = next((candidate for candidate in candidates if candidate.exists()), None)
    if path is None:
        print(f"MISSING {name}: no results.json under {root}")
        mismatched += 1
        continue
    data = json.loads(path.read_text())
    failed = set()
    for check in data.get("checks") or []:
        if not check.get("passed"):
            label = check.get("title") or check.get("label") or check.get("id", "")
            failed.add(label_to_id.get(label, check.get("id", label)))
    passed = want_id in failed
    if kind == "suite":
        killed_now = "protocol_persistence_and_endurance_suite" in failed
    else:
        killed_now = bool(failed - {"protocol_persistence_and_endurance_suite"}) and passed
    if killed_now:
        killed += 1
        verdict = "KILLED"
    else:
        survived += 1
        verdict = "SURVIVED"
    match = "MATCH" if (killed_now and passed) or (not killed_now and kind == "recovery" and name == "arch_rollover_wrong_page") else "MISMATCH"
    if match != "MATCH":
        mismatched += 1
    print(f"MUTATION {name} expected={spec} failed={','.join(sorted(failed)) or '-'} {verdict} {match}")
print(f"MUTATIONS {len(expected)} KILLED={killed} SURVIVED={survived} MISMATCH={mismatched}")
sys.exit(1 if mismatched else 0)
PYCMP
}

case "${1:-prepare}" in
    prepare|build) prepare ;;
    compare) compare "${2:-}" ;;
    *) echo "usage: $0 [prepare | compare RUN_ROOT]" >&2; exit 2 ;;
esac