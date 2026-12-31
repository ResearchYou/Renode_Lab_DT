#!/bin/bash
# one pytest after another: ptseq.sh WORKTREE LOG [paths]
W=$1; L=$2; shift 2
cd "$W" || exit 1
~/lab-scratch/bin/pt-wait.sh
TMPDIR=$HOME/lab-scratch/pt PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=$HOME/Renode_Lab_DT-factory/factory/kit ~/lab-sessions/venv/bin/python -B -m pytest -q -p no:cacheprovider "${@:-tests}" > "$L" 2>&1
echo "rc=$?" >> "$L"
