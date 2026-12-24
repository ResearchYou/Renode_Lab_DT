#!/usr/bin/env bash
# Turn the starter with three stubs into a level's starter: make_level.sh LEVEL FIRMWARE_DIR REFERENCE_SRC
# Each level opens one module; the others are the reference's.
set -euo pipefail
case "$1" in
    1) given="fusion health" ;;   # you write control.c
    2) given="fusion control" ;;  # you write health.c
    3) given="control health" ;;  # you write fusion.c
    *) echo "the level must be 1, 2 or 3" >&2; exit 1 ;;
esac
for module in $given; do
    cp "$3/$module.c" "$2/src/$module.c"
done
