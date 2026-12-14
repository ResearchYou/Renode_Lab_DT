set -u
cd /work/t
west build -p always -b stm32f4_disco -d /tmp/b fw > /tmp/b.log 2>&1 || { tail -30 /tmp/b.log; exit 1; }
for d in 1 2; do
  mkdir -p /tmp/out$d
  t0=$(date +%s.%N)
  timeout 300 renode --disable-xwt --console -e "include @/work/t/probe$d.resc" > /tmp/r$d.log 2>&1 < /dev/null
  rc=$?; t1=$(date +%s.%N)
  echo "== div=$d rc=$rc wall=$(awk -v a=$t0 -v b=$t1 'BEGIN{printf "%.1f", b-a}')"
  grep -i "error\|exception\|could not" /tmp/r$d.log | head -5
  grep -E "CTRL|^0x" /tmp/r$d.log | tail -3
  cat /tmp/out$d/n0.log
done
