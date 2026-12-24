#!/bin/sh
# Prepare or compare the GhostTag mutant matrix.  The rows are in EXPECTED.
#
#   IMAGE=renode-lab/ghosttag:gt21 sh tests/mutations/run_mutations.sh prepare
#   sh tests/mutations/run_mutations.sh compare ~/lab-runs/gt21
#
# prepare writes one firmware tree per row to MUT_TREES and prints its lab command.
# compare exits 1 when a row differs from EXPECTED, has no result, or did not run its
# own firmware (INVALID): such a row is no evidence and is never counted as killed.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$SCRIPT_DIR/../.." && pwd)
MUT_TREES="${MUT_TREES:-/tmp/ghosttag-mut}"
IMAGE="${IMAGE:-renode-lab/ghosttag:gt21}"
OUT_ROOT="${MUT_RUNS:-$HOME/lab-runs/${IMAGE##*:}}"

case "${1:-prepare}" in
    prepare|build)
        exec python3 "$SCRIPT_DIR/matrix.py" prepare "$ROOT" "$MUT_TREES" "$IMAGE" "$OUT_ROOT" ;;
    compare)
        exec python3 "$SCRIPT_DIR/matrix.py" compare "$ROOT" \
            "${2:?usage: run_mutations.sh compare RUN_ROOT}" ;;
    *) echo "usage: $0 [prepare | compare RUN_ROOT]" >&2; exit 2 ;;
esac
