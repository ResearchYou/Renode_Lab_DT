#!/bin/bash
# Cost run: nothing is built. The upload holds these scripts and fw/*.elf of run 1.
# probe_p3.sh <quantum in seconds>
set -u
cd "$(dirname "$0")"
python3 probe_run.py cost --fw /work/p/fw --quantum "$1" || echo RUNNER_FAIL
python3 analyze.py /workspace/output/cost
