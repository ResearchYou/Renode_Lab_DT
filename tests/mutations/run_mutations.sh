#!/bin/sh
# Compare collected runs with tests/mutations/EXPECTED:
#   sh tests/mutations/run_mutations.sh compare ~/lab-runs/yk13
[ "$#" -eq 2 ] && [ "$1" = compare ] || { echo "usage: sh $0 compare RUNS_DIR" >&2; exit 2; }
exec python3 "$(dirname -- "$0")/compare.py" "$2"
