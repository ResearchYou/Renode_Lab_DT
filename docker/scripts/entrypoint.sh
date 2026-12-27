#!/usr/bin/env bash
# Grade /workspace/firmware (the level's student files; the starter's when untouched):
# results.json, report.html and the trusted logs go to /workspace/output.
# Exit code 0 pass, 1 fail, 3 void.
set -uo pipefail
cd /
umask 022
exec python3 -P /workspace/harness/trusted/tools/grade.py
