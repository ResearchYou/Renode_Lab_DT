#!/usr/bin/env bash
# Grade the gateway in /workspace/firmware (the starter when there is none): results.json,
# report.html and the trusted logs go to /workspace/output.  Exit code 0 pass, 1 fail, 3 void.
set -uo pipefail
cd /
umask 022
exec python3 -P /workspace/harness/trusted/tools/grade.py