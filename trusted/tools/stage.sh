#!/bin/bash
# The upload of a pod: the tracked tree plus the hub's cage.py under hub/ (not in git).
#   stage.sh DIR
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd)
hub=${TC_HUB:-$HOME/Renode_Lab_DT-factory/factory/plans/timecage}
rm -rf "$1"
mkdir -p "$1/hub"
cp -r "$root/trusted" "$1/"
cp "$hub/cage.py" "$1/hub/"
