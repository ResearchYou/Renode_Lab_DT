set -u
Z=/opt/zephyrproject/zephyr
echo "== net_if_is_up definition"
grep -rn -A12 "static inline bool net_if_is_up\|bool net_if_is_up" $Z/include/zephyr/net/net_if.h | head -40
echo "== phy drivers"
find $Z/drivers -iname "*phy*" -type f | sort
echo "== phy generic link poll"
for f in $(find $Z/drivers -iname "*phy*.c" | head -10); do echo "--- $f"; grep -n -i -C3 "link\|BMSR\|mdio\|poll\|read" "$f" | head -100; done
echo "== Renode EthernetPhysicalLayer references"
grep -rn "EthernetPhysicalLayer" /opt/renode/platforms /opt/renode/tests /opt/renode/scripts 2>/dev/null | head -30
echo "== Renode tests around SynopsysEthernetMAC"
grep -rln "SynopsysEthernetMAC\|EthernetPhysicalLayer" /opt/renode/tests 2>/dev/null | head -10
for f in $(grep -rln "EthernetPhysicalLayer" /opt/renode/tests 2>/dev/null | head -3); do echo "--- $f"; grep -n -C4 "EthernetPhysicalLayer\|AutoNegotiation\|Link" "$f" | head -100; done
echo "== stm32f7 discovery repl full"
cat /opt/renode/platforms/boards/stm32f7_discovery-bb.repl
echo "== synopsys model strings"
for f in $(find /opt/renode -name "*.dll" | head -20); do strings "$f" 2>/dev/null | grep -i -E "AutoNegotiation|EthernetPhysicalLayer|LinkStatus|EnablePcap|PacketLogger" | sort -u | head -10 && echo "($f)"; done | head -80
