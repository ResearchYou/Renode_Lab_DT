set -u
cd /work/p
mkdir -p /tmp/lab /tmp/out
sed 's/CAN\.STMCAN/CAN.LabSTMCAN/g' /opt/renode/platforms/cpus/stm32f4.repl > /tmp/lab/stm32f4-lab.repl
cp /opt/renode/platforms/boards/stm32f4_discovery*.repl /tmp/lab/
sed -i 's#"platforms/cpus/stm32f4.repl"#"/tmp/lab/stm32f4-lab.repl"#' /tmp/lab/stm32f4_discovery*.repl
cp /tmp/lab/stm32f4_discovery-kit.repl /tmp/lab/board.repl
grep -n "can" /tmp/lab/stm32f4-lab.repl | head -8
west build -p always -b stm32f4_disco -d /tmp/b can2/node > /tmp/b.log 2>&1 || { tail -30 /tmp/b.log; exit 1; }
mkdir -p /tmp/out2
/usr/bin/time -v -o /tmp/time.txt timeout 300 renode --disable-xwt --console -e "include @/work/p/can2/probe.resc" > /tmp/renode.log 2>&1 < /dev/null
echo "renode rc=$?"
grep -i "error\|exception" /tmp/renode.log | grep -v WARNING | head -5
for n in 0 1; do echo "-- n$n"; grep -v "^\s*$" /tmp/out/n$n.log | head -12; grep -c "^RX\|^TX" /tmp/out/n$n.log; grep "^RX\|^TX" /tmp/out/n$n.log | tail -3; done
echo "== console lines $(wc -l < /tmp/renode.log)"; grep -v "^\s*$" /tmp/renode.log | sed -E "s/^[0-9:.]+ //; s/0x[0-9A-Fa-f]+/X/g; s/[0-9]+/N/g" | sort | uniq -c | sort -rn | head -12 | cut -c1-200
grep -E "Maximum resident|Elapsed" /tmp/time.txt
grep -h "^END" /tmp/out/n*.log
