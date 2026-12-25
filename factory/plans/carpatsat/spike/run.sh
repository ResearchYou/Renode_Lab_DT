#!/bin/bash
# Build the cs01 firmware, generate the LabSTMCAN Renode script and run 124 virtual seconds.
set -u
cd /work/p
OUT=/tmp/cs_out
rm -rf "$OUT"; mkdir -p "$OUT"

t0=$(date +%s.%N)
west build -p always -b stm32f4_disco -d /tmp/b fw > /tmp/b.log 2>&1
brc=$?
if [ $brc -ne 0 ]; then
  tail -40 /tmp/b.log
  echo "@@BUILD_FAIL rc=$brc"
  exit 1
fi
echo "== build ok"

python3 gen_resc.py --elf /tmp/b/zephyr/zephyr.elf --out-dir "$OUT" \
  --model /work/p/renode/LabSTMCAN.cs --seconds 124 > /tmp/gen.log 2>&1 || {
  cat /tmp/gen.log
  echo "@@GEN_FAIL"
  exit 1
}
echo "== resc written"
echo "== runtime: $(command -v renode) $(file -b "$(readlink -f "$(command -v renode)")" 2>/dev/null | cut -c1-120)"

# Keep Renode's stdin pipe open: with < /dev/null Renode's ConsoleIOSource loops on EOF
# and its BlockingCollection grows until the 2 GiB pod limit kills it (cs01-r01..r04).
t1=$(date +%s.%N)
timeout 360 renode --disable-xwt --console -e "include @$OUT/cs01.resc" > /tmp/renode.log 2>&1 < <(sleep 400) &
rpid=$!
seen=0
while kill -0 "$rpid" 2>/dev/null; do
  sleep 10
  if [ -f /tmp/renode.log ]; then
    n=$(wc -l < /tmp/renode.log)
    if [ "$n" -gt "$seen" ]; then
      tail -n "+$((seen + 1))" /tmp/renode.log | grep -E 'DRV|CUT|HOLD|RELEASE|exception|Exception|ERROR|error' | head -20
      seen=$n
    fi
  fi
  rchildren=$(ps --ppid "$rpid" -o pid= 2>/dev/null | tr '\n' ' ')
  rss=0
  for cp in $rchildren; do
    v=$(awk '/VmRSS/{print $2}' /proc/"$cp"/status 2>/dev/null || true)
    rss=$((rss + ${v:-0}))
  done
  logsz=$(stat -c%s /tmp/renode.log 2>/dev/null || echo 0)
  last_radio=$(tail -1 "$OUT/radio.log" 2>/dev/null || true)
  last_obc=$(tail -1 "$OUT/obc.log" 2>/dev/null || true)
  echo "MON rss_kb=${rss} renode_log_bytes=${logsz} radio_last=${last_radio} obc_last=${last_obc}"
done
wait "$rpid"
rc=$?
t2=$(date +%s.%N)
cp /tmp/renode.log "$OUT/renode.log"
python3 - "$OUT/runmeta.json" "$rc" "$t0" "$t1" "$t2" <<'PYEOF'
import json, sys
out, rc, t0, t1, t2 = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5])
with open(out, "w") as f:
    json.dump({"rc": rc, "build_wall_s": round(t1 - t0, 3),
               "renode_wall_s": round(t2 - t1, 3),
               "total_wall_s": round(t2 - t0, 3)}, f)
PYEOF
echo "== renode rc=$rc $(cat "$OUT/runmeta.json")"
grep -iE 'exception|error|could not|unhandled' /tmp/renode.log | grep -v WARNING | head -10
python3 analyze.py "$OUT" > "$OUT/summary.txt" 2>&1 || true
cat "$OUT/summary.txt"
for n in bus radio obc; do
  echo "-- $n tail"
  tail -5 "$OUT/$n.log" 2>/dev/null
done
exit $rc