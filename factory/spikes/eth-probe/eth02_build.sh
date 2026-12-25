#!/bin/bash
# eth02_build.sh <extra overlay or ""> <role>...  -> /workspace/output/fw/<role>.elf (stripped) + zephyr.dts
set -u
extra="$1"
shift
O=/workspace/output/fw
mkdir -p $O
strip=$(find /opt/zephyr-sdk* -name 'arm-zephyr-eabi-strip' | head -1)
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
  "$strip" -o $O/$role.elf $d/zephyr/zephyr.elf
  cp $d/zephyr/zephyr.dts $O/$role.zephyr.dts
  grep -E "CONFIG_(PHY|ETH_STM32|MDIO)" $d/zephyr/.config > $O/$role.config
  echo "BUILD_OK $role $(stat -c %s $O/$role.elf) bytes stripped"
done
echo "== PHY node in server zephyr.dts"
grep -n -B3 -A6 "ethernet-phy@0" $O/server.zephyr.dts
echo "== server PHY config"
grep -E "CONFIG_PHY_(FIXED|GENERIC_MII|MII)|CONFIG_ETH_STM32_HAL_API" $O/server.config
