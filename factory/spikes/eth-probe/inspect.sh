set -u
echo "== pwd/env"
pwd; which renode west arm-zephyr-eabi-gcc 2>&1
echo "ZEPHYR_BASE=${ZEPHYR_BASE:-unset} ZEPHYR_SDK_INSTALL_DIR=${ZEPHYR_SDK_INSTALL_DIR:-unset}"
renode --version 2>&1 | head -5
west --version 2>&1
west topdir 2>&1
echo "== renode platforms candidates"
find / -type f \( -name "stm32f746g_disco.repl" -o -name "nucleo_f746zg.repl" -o -name "sam_e70_xplained.repl" \) 2>/dev/null
echo "== SynopsysEthernetMAC occurrences"
grep -rl "SynopsysEthernetMAC" /opt /usr /root 2>/dev/null | head -30
echo "== CreateSwitch docs/source grep"
grep -rn "CreateSwitch" /opt/renode* /usr/share/renode* 2>/dev/null | head -10
find / -name "Network.cs" 2>/dev/null | head
echo "== zephyr boards"
ls -d ${ZEPHYR_BASE:-/opt/zephyrproject/zephyr}/boards/*/*f746* ${ZEPHYR_BASE:-/opt/zephyrproject/zephyr}/boards/*/*e70* 2>/dev/null
echo "== modules"
ls ${ZEPHYR_BASE:-/opt/zephyrproject/zephyr}/../modules/* 2>/dev/null | head -60
echo "== west manifest projects"
west list 2>&1 | head -40
echo "== net samples"
ls ${ZEPHYR_BASE:-/opt/zephyrproject/zephyr}/samples/net/sockets 2>/dev/null
