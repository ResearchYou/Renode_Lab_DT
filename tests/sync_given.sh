#!/usr/bin/env bash
# Copy the given files (trusted/given) and the build files into the starters and the references.
#
#     tests/sync_given.sh          # after a change in trusted/given; tests/test_trees.py checks it
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
for pair in firmware:l1 reference/firmware-l1:l1 levels/2/firmware:l2 reference/firmware-l2:l2; do
    tree="${pair%:*}" level="${pair#*:}"
    mkdir -p "$tree/include" "$tree/src"
    cp trusted/given/common/include/*.h "$tree/include/"
    cp trusted/given/common/src/*.c "$tree/src/"
    cp "trusted/given/$level/src/pmu.c" "$tree/src/"
    [ "$level" = l1 ] || cp trusted/given/l2/include/*.h "$tree/include/"
    [ "$tree" = firmware ] || cp firmware/CMakeLists.txt firmware/prj.conf "$tree/"
done
