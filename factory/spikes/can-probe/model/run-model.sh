set -u
cd /work/p
mkdir -p /tmp/lab
sed 's/CAN\.STMCAN/CAN.LabSTMCAN/g' /opt/renode/platforms/cpus/stm32f4.repl > /tmp/lab/stm32f4-lab.repl
cp /opt/renode/platforms/boards/stm32f4_discovery*.repl /tmp/lab/
sed -i 's#"platforms/cpus/stm32f4.repl"#"/tmp/lab/stm32f4-lab.repl"#' /tmp/lab/stm32f4_discovery*.repl
cp /tmp/lab/stm32f4_discovery-kit.repl /tmp/lab/board.repl
grep -n "stm32f4-lab\|STMCAN" /tmp/lab/*.repl | head -6
for r in plain rtr dlc0; do sed -e 's#@platforms/boards/stm32f4_discovery-kit.repl#@/tmp/lab/board.repl#' -e '1i include @/work/p/model/LabSTMCAN.cs' $r.resc > /tmp/lab/$r.resc; done
head -3 /tmp/lab/rtr.resc
west build -p always -b stm32f4_disco -d /tmp/b node > /tmp/b.log 2>&1 || { tail -20 /tmp/b.log; exit 1; }
for r in plain rtr dlc0; do
  rm -rf /tmp/out; mkdir -p /tmp/out
  timeout 240 renode --disable-xwt --console -e "include @/tmp/lab/$r.resc" > /tmp/renode-$r.log 2>&1
  echo "===== $r rc=$?"; grep -i "error\|exception" /tmp/renode-$r.log | grep -v WARNING | head -5
  for n in 0 1; do echo "-- n$n"; grep -v "^\s*$" /tmp/out/n$n.log | tail -4; done
done
