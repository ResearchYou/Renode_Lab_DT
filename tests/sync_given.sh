#!/usr/bin/env bash
# Copy the grader's given files into the starter and the reference. The grader does the same to every tree.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
for tree in firmware reference/firmware-l1; do
    cp -r "$root/trusted/given/." "$root/$tree/"
done
for tree in levels/2/firmware reference/firmware-l2; do
    cp -r "$root/levels/2/given/." "$root/$tree/"
done
