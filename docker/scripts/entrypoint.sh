#!/usr/bin/env bash
# Grade the firmware in /workspace/firmware: exec /workspace/scripts/entrypoint.sh
# The level is baked into the image (--build-arg VG_LEVEL=1|2|3). Results go to /workspace/output.
# Everything, with the exit codes and the instructor's settings, is in harness/harness/grade.py.
set -uo pipefail
cd /
umask 022
exec python3 -P /workspace/harness/harness/grade.py
