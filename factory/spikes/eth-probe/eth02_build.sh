#!/bin/bash
# eth02_build.sh <extra overlay or ""> <role>...  -> /workspace/build/<role>/zephyr/zephyr.elf
# and /workspace/output/fw/<role>.{zephyr.dts,config}
set -u
extra="$1"
shift
O=/workspace/output/fw
mkdir -p $O
for role in "$@"; do
  case $role in server) n=0 ;; client) n=1 ;; noise) n=2 ;; *) exit 2 ;; esac
  ovl=/work/p/role-$role.overlay
  if [ -n "$extra" ]; then ovl="$ovl;/work/p/$extra"; fi
  d=/workspace/build/$role
  if ! west build -p always -b stm32f746g_disco -d $d /work/p/node -- \
      -DAPP_ROLE=$n "-DEXTRA_DTC_OVERLAY_FILE=$ovl" > $O/build-$role.log 2>&1; then
    echo "BUILD_FAIL $role"
    grep -n -i -m8 "error\|undefined reference" $O/build-$role.log
    exit 1
  fi
  cp $d/zephyr/zephyr.dts $O/$role.zephyr.dts
  grep -E "CONFIG_(PHY|ETH_STM32|MDIO|NET_IPV6)" $d/zephyr/.config > $O/$role.config
  echo "BUILD_OK $role $(stat -c %s $d/zephyr/zephyr.elf) bytes"
done
echo "== PHY node in server zephyr.dts"
grep -n -B3 -A8 "ethernet-phy@0" $O/server.zephyr.dts
echo "== server PHY/ETH config"
grep -E "CONFIG_PHY_(FIXED|GENERIC_MII|MII)|CONFIG_ETH_STM32_HAL_API|CONFIG_NET_IPV6=" $O/server.config
