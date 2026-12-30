#!/usr/bin/env bash
# launch-session.sh TAG PERSONA IMAGE SURFACE HINTS RESULTS SESSION_MIN BLOCK_MIN TIMEOUT CHECK_CMD [K=V ...]
# RUN_CPU, RUN_MEM: what a graded run asks of the cluster (2, 3Gi; its peak is under 2 GiB, the quota is 22 GiB).
# Runs one persona session; the caller detaches it (setsid nohup). Last log line: "<persona> exit=<rc>".
export PATH=~/lab-sessions/venv/bin:$HOME/Renode_Lab_DT-factory/factory/bin:$PATH
cd ~/Renode_Lab_DT-factory || exit 2
tag=$1 persona=$2 image=$3 surface=$4 hints=$5 results=$6 smin=$7 bmin=$8 tmo=$9 check=${10}
shift 10
envs=()
chk=()
[ -n "$check" ] && chk=(--check-cmd "$check")
for kv in "$@"; do envs+=(--env "$kv"); done
log=~/lab-sessions/logs/$tag-$persona.log
python factory/personas/session.py start --persona factory/personas/library/$persona.yaml \
  --image "renode-lab/$image" --surface ~/lab-sessions/surfaces/$surface \
  --hints factory/personas/hints/$hints "${envs[@]}" \
  --session-minutes "$smin" --block-minutes "$bmin" --timeout "$tmo" \
  --cpu "${RUN_CPU:-2}" --mem "${RUN_MEM:-3Gi}" \
  "${chk[@]}" \
  --sessions-root ~/lab-sessions --results-dir factory/results/personas/$results >> "$log" 2>&1
echo "$persona exit=$?" >> "$log"
