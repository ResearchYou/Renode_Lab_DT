#!/bin/sh
# Make the firmware tree of one mutant: apply.sh MUTANT DESTINATION
#
# DESTINATION/reference/firmware is then what a run uploads (--firmware).
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
patch_file="$root/tests/mutations/$1.patch"
[ -f "$patch_file" ] || { echo "no such mutant: $1" >&2; exit 2; }
mkdir -p "$2"
cp -R "$root/reference" "$2/"
patch -s -p1 -d "$2" <"$patch_file"
