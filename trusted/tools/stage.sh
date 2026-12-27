#!/bin/bash
# The upload of a pod: the trusted tree and the reference.
#   stage.sh DIR
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd)
rm -rf "$1"
mkdir -p "$1"
cp -r "$root/trusted" "$1/"
if [ -d "$root/reference" ]; then cp -r "$root/reference" "$1/"; fi
