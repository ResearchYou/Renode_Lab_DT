#!/bin/bash
# On the laptop: copy the tree and freshly drawn plans into DIR, the directory `lab run` uploads.
#   stage.sh DIR "plan=gen_plan arguments" ...
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd)
dir=$1
shift
rm -rf "$dir"
mkdir -p "$dir/plans"
cp -r "$root/firmware" "$root/trusted" "$root/reference" "$dir/"
for p in "$@"; do
  # shellcheck disable=SC2086
  python3 "$root/trusted/tools/gen_plan.py" ${p#*=} --out "$dir/plans/${p%%=*}.txt"
done
