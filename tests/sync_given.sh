#!/usr/bin/env bash
# Copy the given files (trusted/given, given_l2) into the starter and the reference.
#
#     tests/sync_given.sh          # after a change in trusted/given; tests/test_trees.py checks it
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
for tree in firmware reference/firmware-l1 levels/2/firmware reference/firmware-l2; do
    cp -r trusted/given/. "$tree/"
    case "$tree" in *2*) cp -r trusted/given_l2/. "$tree/" ;; esac
    case "$tree" in
        reference/firmware-l1) cp -r firmware/tests "$tree/" ;;
        reference/firmware-l2) cp -r levels/2/firmware/tests "$tree/" ;;
    esac
done
