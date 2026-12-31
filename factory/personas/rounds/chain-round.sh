#!/usr/bin/env bash
# chain-round.sh TAG IMAGE SURFACE HINTS RESULTS SESSION_MIN "persona persona ..."
# Environment: BMIN block minutes (20), TMO run timeout in s (600), CHECK the check command (none).
# One persona round, chain.conc sessions of it at a time (CONC overrides it for one of two rounds that run together); chain.stop stops new launches; none in
# the hours 03 and 04 (engine restart at 04:00), none that could still run at 03:50, and none after TOKEN_GUARD. With TOKEN_END
# (when the owner token expires) also none whose SESSION_MIN minutes would pass it. SESSION_MIN is the persona's own
# clock; WALL_MIN is how long a session may really take (default SESSION_MIN): 354 sessions since 28 Dec took 7 minutes
# in the middle, only PressGuard, SkyPatch and PinVault more than 60.
cd ~/lab-sessions/logs
tag=$1 image=$2 surface=$3 hints=$4 results=$5 smin=$6 who=$7
END=$(date -d "${TOKEN_GUARD:-2026-12-28 18:00}" +%s)
# A participant tree with host tests has a quick check: the round must pass its command (26 Dec:
# VoltChain bms16 and GridSync gs06 ran without theirs). NOCHECK=1 says the round is meant so.
if [ -z "${CHECK:-}" ] && [ -z "${NOCHECK:-}" ] && [ -d ~/lab-sessions/surfaces/$surface/firmware/tests ]; then
  echo "REFUSED $tag: $surface has firmware/tests and CHECK is empty $(date +%H:%M)" >> chain.log; exit 2
fi
# A session that starts now has ended by the time given in epoch seconds.
wall=${WALL_MIN:-$smin}
ends_by() { [ $(( ${NOW:-$(date +%s)} + wall * 60 )) -le "$1" ]; }
# The next 03:50: a session never straddles the engine's restart.
restart() { local n=${NOW:-$(date +%s)} r; r=$(date -d "$(date -d "@$n" +%F) 03:50" +%s); [ "$n" -lt "$r" ] || r=$(date -d "$(date -d "@$n" +%F) 03:50 tomorrow" +%s); echo "$r"; }
if [ "${1:-}" = --may-start ]; then wall=$2; ends_by "$(restart)" && echo yes || echo no; exit 0; fi
running() { pgrep -fc "launch-session.sh ($tag) "; }
# sessions.max: sessions of all rounds together (six FEP streams less the workers that run); read before every launch.
all_running() { pgrep -fc "launch-session.sh [^ ]+ [a-z]+-[a-z]+ "; }
# mem.min: MiB that must be available before a launch (a session takes about 450; an OOM kills every agent on the machine).
mem_ok() { [ "$(awk '/^MemAvailable/ {print int($2/1024)}' /proc/meminfo)" -ge "$(cat mem.min 2>/dev/null || echo 0)" ]; }
if [ "${1:-}" = --memory-ok ]; then mem_ok && echo yes || echo no; exit 0; fi
# A stop or a guard ends the launches, not the round: the sessions that run are waited for, because the caller's unit takes them
# along when it ends (31 Dec 10:20: uv18-l3 darius-stan was killed in its third run).
cut=""
for p in $who; do
  while :; do
    [ -f chain.stop ] && { echo "stopped before $tag $p $(date +%H:%M)" >> chain.log; cut=1; break 2; }
    [ "$(date +%s)" -ge "$END" ] && { echo "token guard before $tag $p" >> chain.log; cut=1; break 2; }
    if [ -n "${TOKEN_END:-}" ] && ! ends_by "$(date -d "$TOKEN_END" +%s)"; then echo "token ends before $tag $p could" >> chain.log; cut=1; break 2; fi
    h=$(date +%H)
    if [ "$h" != 03 ] && [ "$h" != 04 ] && ends_by "$(restart)" && [ "$(running)" -lt "${CONC:-$(cat chain.conc 2>/dev/null || echo 1)}" ] \
      && [ "$(all_running)" -lt "$(cat sessions.max 2>/dev/null || echo 6)" ] && mem_ok; then break; fi
    sleep "${STEP:-20}"
  done
  echo "start $tag $p $(date +%H:%M)" >> chain.log
  setsid nohup ./launch-session.sh "$tag" "$p" "$image" "$surface" "$hints" "$results" "$smin" "${BMIN:-20}" "${TMO:-600}" "${CHECK:-}" >/dev/null 2>&1 &
  sleep "${STEP:-8}"
done
while [ "$(running)" -ge 1 ]; do sleep "${STEP:-20}"; done
echo "ROUND $tag DONE${cut:+, cut short} $(date +%H:%M)" >> chain.log
# 30 Dec: two scenarios' host suites had failed correct firmwares for whole rounds; look at every round for it.
[ -n "${NOREPLAY:-}" ] || setsid nohup bash ./replay-round.sh "$tag" "$results" >/dev/null 2>&1 &
