#!/bin/bash
# waitunits.sh MINUTES UNIT...: ends when none of the units factory-UNIT runs any more, or after MINUTES
end=$(( $(date +%s) + $1 * 60 )); shift
while [ "$(date +%s)" -lt "$end" ]; do
  on=""; for u in "$@"; do systemctl --user is-active -q "factory-$u" && on="$on $u"; done
  [ -z "$on" ] && { echo "all done $(date +%H:%M)"; exit 0; }
  sleep 20
done
echo "time is up, still running:$on"
