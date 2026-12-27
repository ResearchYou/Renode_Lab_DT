set -u
Z=/opt/zephyrproject/zephyr
echo "== eth driver files"
find $Z/drivers/ethernet -path "*stm32*" -type f | sort
echo "== grep 0x38 / MACDBGR / link poll in stm32 driver"
grep -rn -i "0x38\|DBGR\|link.*poll\|phy_start\|ENOTSUP\|EALREADY" $Z/drivers/ethernet/stm32_hal* $Z/drivers/net/phy* 2>/dev/null | head -80
echo "== hal eth common around PHY"
for f in $(find $Z/drivers/ethernet -name "eth_stm32_hal*.c" | head -5); do echo "--- $f"; grep -n -i -C3 "phy\|link\|read32\|readl\|sys_read\|0x38" "$f" | head -120; done
echo "== errno 120"
grep -rn "120" $Z/include/zephyr/sys/errno* $Z/lib/libc/minimal/include/errno.h 2>/dev/null | head
find $Z -name "errno.h" | head -10
for f in $(find $Z -name "errno.h" | head -5); do echo "--- $f"; grep -n "EALREADY\|ENOTSUP\|EIO\|ENETDOWN\|120" "$f" | head; done
echo "== net_if_up implementation"
grep -rn -A40 "int net_if_up" $Z/subsys/net/ip/net_if.c | head -80
echo "== phy driver Kconfig"
grep -rn "config PHY\|PHY_GENERIC\|menuconfig PHY\|ethernet-phy" $Z/drivers/net $Z/drivers/ethernet/Kconfig* 2>/dev/null | head -40
echo "== synopsys model strings maybe"
grep -rn -a "offset 0x38\|MACDBGR\|Unhandled read" /opt/renode 2>/dev/null | head -5
