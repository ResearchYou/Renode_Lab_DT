#!/usr/bin/env bash
# round-queue.sh LIST LANES: persona rounds from a list, each once its flag file exists; the list may grow while this runs.
# LIST, tab-separated: TAG IMAGE HINTS RESULTS SESSION_MIN TMO FLAG CHECK; the first line that is ready and not taken goes next.
# Ends at TOKEN_GUARD, with chain.stop, or with a line "END" once every line above it is done.
export PATH=~/lab-sessions/venv/bin:$HOME/Renode_Lab_DT-factory/factory/bin:$PATH
cd ~/lab-sessions/logs || exit 2
list=$1 lanes=$2
export TOKEN_GUARD="${TOKEN_GUARD:?}" TOKEN_END="${TOKEN_END:?}" CONC="${CONC:-2}" WALL_MIN="${WALL_MIN:-60}" RUN_CPU=1 RUN_MEM=2Gi
WHO="darius-stan ana-georgescu andrei-ionescu cristian-neagu ioana-popescu sofia-martins"
mkdir -p round-claims
over() { [ -f chain.stop ] || [ "$(date +%s)" -ge "$(date -d "$TOKEN_GUARD" +%s)" ]; }
probe_ok() { # first token within 5 s
  local t
  t=$(python ~/Renode_Lab_DT-factory/factory/bin/fep-probe.py 2>/dev/null | sed -n 's/^probe: first token after \([0-9.]*\) s.*/\1/p')
  [ -n "$t" ] && python -c "import sys; sys.exit(0 if float('$t') <= 5 else 1)"
}
lane() {
  local tag image hints results min tmo flag check surf open
  while ! over; do
    open=0
    while IFS=$'\t' read -r tag image hints results min tmo flag check <&3; do
      case $tag in ''|'#'*) continue;; END) [ $open = 0 ] && return; break;; esac
      [ -d "round-claims/$tag" ] && continue
      open=1
      [ -e "${flag/#\~/$HOME}" ] || continue
      surf=${image/:/-}
      [ -d ~/lab-sessions/surfaces/"$surf"/firmware ] || continue
      if [ ! -f ~/Renode_Lab_DT-factory/factory/personas/hints/"$hints" ]; then
        mkdir "round-claims/$tag" 2>/dev/null && echo "NO HINTS $hints $(date +%H:%M)" >> chain.log; continue; fi
      probe_ok || { echo "engine slow before $tag $(date +%H:%M)" >> chain.log; break; }
      mkdir "round-claims/$tag" 2>/dev/null || continue
      TMO=$tmo CHECK="$check" ./chain-round.sh "$tag" "$image" "$surf" "$hints" "$results" "$min" "$WHO" 3<&-
      break
    done 3< "$list"
    sleep "${PAUSE:-30}"
  done
}
echo "QUEUE starts $(date +%H:%M)" >> chain.log
for _ in $(seq "$lanes"); do lane & sleep "${PAUSE:-7}"; done
wait
sleep "${PAUSE:-10}"; while pgrep -f replay-round.sh > /dev/null; do sleep 20; done  # the unit ends with this script
echo "QUEUE DONE $(date +%H:%M)" >> chain.log
exit
