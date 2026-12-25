#!/usr/bin/env bash
# Copy the given files (trusted/given) into the starter and the reference.
#
#     tests/sync_given.sh          # after a change in trusted/given; tests/test_trees.py checks it
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
for tree in firmware reference/firmware-l1; do
    cp -r trusted/given/. "$tree/"
    [ "$tree" = firmware ] || cp -r firmware/tests "$tree/"
done
