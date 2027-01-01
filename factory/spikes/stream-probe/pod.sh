#!/bin/bash
set -u
export PYTHONDONTWRITEBYTECODE=1
echo "POD_START $(date -u +%H:%M:%S) mode=${1:-}"
bash /work/p/query_zephyr.sh || true
python3 /work/p/suite.py "$1"
echo "POD_END $(date -u +%H:%M:%S) rc=$?"
