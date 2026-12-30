#!/usr/bin/env bash
# 30 Dec, chain j: PinVault level 2 again on pv11 (host suite corrected), then CarpatSat level 2 on cs16 (same reason).
# A round starts when the orchestrator has promoted the image and touched its file: ~/lab-runs/pv11/PROMOTED,
# ~/lab-runs/cs16/PROMOTED. 180 persona minutes for PinVault, the scenario's own for CarpatSat.
# chain-round.sh starts nothing in the hours 03 and 04 (engine restart at 04:00).
P=J
export PATH=~/lab-sessions/venv/bin:$HOME/Renode_Lab_DT-factory/factory/bin:$PATH
cd ~/lab-sessions/logs
export TOKEN_GUARD='2026-12-30 13:00'  # the owner token ends 30 Dec 14:44
WHO="darius-stan ana-georgescu andrei-ionescu cristian-neagu ioana-popescu sofia-martins"
guard() { [ -f chain.stop ] && exit 0; [ "$(date +%s)" -ge "$(date -d "$TOKEN_GUARD" +%s)" ] && { echo "DAY30J token guard $(date +%H:%M)" >> chain.log; exit 0; }; }
probe_ok() { # first token within 5 s
  local t
  t=$(python ~/Renode_Lab_DT-factory/factory/bin/fep-probe.py 2>/dev/null | sed -n 's/^probe: first token after \([0-9.]*\) s.*/\1/p')
  [ -n "$t" ] && python -c "import sys; sys.exit(0 if float('$t') <= 5 else 1)"
}
engine() { # one fast probe; waits and says so once when the engine is slow
  local waited=0
  while :; do
    guard
    if probe_ok; then [ $waited = 1 ] && echo "engine answers $(date +%H:%M)" >> chain.log; return; fi
    [ $waited = 0 ] && echo "engine slow, waiting $(date +%H:%M)" >> chain.log
    waited=1; sleep 60
  done
}
round() { # TAG IMAGE HINTS RESULTS MIN TMO [CHECK]
  local tag=$1 image=$2 hints=$3 results=$4 min=$5 tmo=$6 check=${7:-} surf=${2/:/-}
  guard
  grep -q "^ROUND $tag DONE" chain.log && return
  [ -d ~/lab-sessions/surfaces/$surf/firmware ] || { echo "NO SURFACE $surf $(date +%H:%M)" >> chain.log; return; }
  [ -f ~/Renode_Lab_DT-factory/factory/personas/hints/$hints ] || { echo "NO HINTS $hints $(date +%H:%M)" >> chain.log; return; }
  engine
  if [ -n "$check" ]; then CHECK="$check" TMO=$tmo ./chain-round.sh "$tag" "$image" "$surf" "$hints" "$results" "$min" "$WHO"
  else TMO=$tmo ./chain-round.sh "$tag" "$image" "$surf" "$hints" "$results" "$min" "$WHO"; fi
}
wait_for() { until [ -f "$1" ]; do guard; sleep 30; done; }
echo "DAY30J waits for the promotions $(date +%H:%M)" >> chain.log
wait_for ~/lab-runs/pv11/PROMOTED
echo "DAY30J starts $(date +%H:%M)" >> chain.log
round pv11-l2 pinvault:pv11-l2 pinvault-pv11-l2.md pinvault 180 900 'bash /workspace/firmware/tests/run.sh'
wait_for ~/lab-runs/cs16/PROMOTED
round cs16-l2 carpatsat:cs16-l2 carpatsat-cs16-l2.md carpatsat 180 900
echo "DAY30J DONE $(date +%H:%M)" >> chain.log
