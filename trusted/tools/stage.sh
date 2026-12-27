#!/bin/bash
# Put what a pod needs (and nothing else: the tree holds the owner's credential file) into DIR.
#   stage.sh DIR
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
rm -rf "$1"
mkdir -p "$1/trusted"
cp -r "$ROOT/firmware" "$1/"
cp -r "$ROOT/trusted/renode" "$ROOT/trusted/tools" "$ROOT/trusted/smoke" "$1/trusted/"
python3 "$ROOT/trusted/tools/gen_measure_plans.py" "$1/plans"
