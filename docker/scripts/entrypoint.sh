#!/bin/bash
# Grade /workspace/firmware: results.json and report.html in /workspace/output, also when the
# build fails. Exit code: 0 pass, 1 fail, 3 void (the platform could not judge the run).
# harness/run_lab.py has the order of the steps.
set -uo pipefail

RESULTS=/workspace/output/results.json
rm -f "$RESULTS"
# -P and /: no module is imported from a participant's directory.
cd / && python3 -P /workspace/harness/run_lab.py
code=$?
# A grader that dies exits with 1, like a failed run. Without its file nothing was judged.
if [ ! -s "$RESULTS" ]; then
    echo ">>> THE PLATFORM COULD NOT JUDGE THIS RUN; IT DOES NOT COUNT <<<"
    code=3
fi
exit "$code"
