#!/bin/sh
# Pack the first Renode run of a new grader: pack.sh DIR
#
# DIR then holds the harness, both starters and references, and probe.sh. It runs in the plain
# base image, so nothing has to be built first:
#
#   lab run --image renode-lab/base:zephyr4.4.1-renode1.16.1-kit1.5.0 --firmware DIR \
#       --firmware-path /work/t --cmd 'bash /work/t/probe.sh' --collect /work/out ...
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
mkdir "$1"
cp -R "$root/harness" "$root/docker/scripts/entrypoint.sh" "$root/firmware" "$root/firmware-l4" "$1/"
cp -R "$root/reference/firmware" "$1/reference"
cp -R "$root/reference/firmware-l4" "$1/reference-l4"
cp "$root/tests/renode/probe.sh" "$root/tests/renode/failed.py" "$root/tests/renode/hook_cut.resc" "$1/"
find "$1" -name __pycache__ -type d -prune -exec rm -r {} +
