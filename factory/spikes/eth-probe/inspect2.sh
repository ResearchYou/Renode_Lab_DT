set -u
echo "== multi-node sam_e70.resc"
cat /opt/renode/scripts/multi-node/sam_e70.resc 2>&1
echo "== platform boards list"
find /opt/renode/platforms -type f | grep -Ei "f746|f7|e70|sam_|nucleo" | head -40
echo "== stm32f746.repl ethernet"
grep -n -i -C4 "ethernet\|Synopsys" /opt/renode/platforms/cpus/stm32f746.repl 2>&1
echo "== stm32f4.repl ethernet"
grep -n -i -C4 "ethernet\|Synopsys" /opt/renode/platforms/cpus/stm32f4.repl 2>&1
echo "== candidate board repls content"
for f in /opt/renode/platforms/boards/*f746* /opt/renode/platforms/boards/*e70* /opt/renode/platforms/boards/*stm32f7*; do
  [ -f "$f" ] && { echo "--- $f"; cat "$f"; }
done
echo "== zephyr board dirs"
ls /opt/zephyrproject/zephyr/boards/st/nucleo_f746zg /opt/zephyrproject/zephyr/boards/st/stm32f746g_disco 2>&1
for f in /opt/zephyrproject/zephyr/boards/st/nucleo_f746zg/nucleo_f746zg.dts /opt/zephyrproject/zephyr/boards/st/stm32f746g_disco/stm32f746g_disco.dts; do
 [ -f "$f" ] && { echo "--- $f eth grep"; grep -n -i -C3 "ethernet\|mac\|phy" "$f"; }
done
echo "== hal eth headers"
find /opt/zephyrproject/modules/hal/stm32 -name "*hal_eth.h" | head
find /opt/zephyrproject/modules/hal/stm32 -path "*stm32f7*" -name "*.c" | head -5
echo "== driver files"
ls /opt/zephyrproject/zephyr/drivers/ethernet | head -40
grep -n "stm32f7\|st,stm32-ethernet" /opt/zephyrproject/zephyr/drivers/ethernet/eth_stm32_hal.c | head -20
echo "== renode mac switch tests"
grep -rn "CreateSwitch" /opt/renode/tests/network-server/NetworkServer.robot | head
sed -n 1,60p /opt/renode/tests/network-server/NetworkServer.robot
