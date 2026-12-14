set -u
cd /work/p
west build -p always -b stm32f4_disco -d /tmp/b node > /tmp/b.log 2>&1 || { grep -m5 -B2 -A8 "error" /tmp/b.log; exit 1; }
echo "== build ok"
for r in ${RESCS:-serial par}; do
  rm -rf /tmp/out; mkdir -p /tmp/out
  s=$(date +%s.%N)
  timeout 240 renode --disable-xwt --console -e "include @/work/p/$r.resc" > /tmp/renode-$r.log 2>&1
  rc=$?; e=$(date +%s.%N)
  echo "===== $r renode rc=$rc wall=$(echo "$e - $s" | bc)"
  grep -i "exception\|error\|crash\|unhandled" /tmp/renode-$r.log | grep -v "WARNING" | head -8
  grep -c WARNING /tmp/renode-$r.log
  for n in 0 1; do echo "-- n$n"; grep -v "^\s*$" /tmp/out/n$n.log | tail -8; done
done
