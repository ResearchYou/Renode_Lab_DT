#!/usr/bin/env bash
# Run the HALO-7 scenario against the participant firmware in /workspace/firmware.
#
#     /workspace/scripts/entrypoint.sh
#
# The scenario level is baked into the image (docker build --build-arg HALO_LEVEL=1|2, default
# 2) and can be overridden with HALO_LEVEL. The harness (trusted/ minus reference/, root-owned)
# lives in /workspace/harness: run_eval.sh builds the flight computer as uid 65534 in a copy,
# builds the trusted bus controller as root, runs both in Renode for 10 virtual s and calls
# lab_results.py, which writes /workspace/output/results.json (labkit format) and report.html.
# Exits 0 only when every check passed. A build failure still writes the report with the
# compiler log.
set -uo pipefail

export HALO_LEVEL="${HALO_LEVEL:-2}"
exec bash /workspace/harness/harness/run_eval.sh /workspace/firmware /workspace/output