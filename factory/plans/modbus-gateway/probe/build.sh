#!/bin/bash
# build.sh <role>...  -> /workspace/build/<role>/zephyr/zephyr.elf, stripped copy in /workspace/output/fw.
# Roles: gw, gw-ctx2, gw-conn2, gw-poll2 (the gateway with one network limit at 2), c1, c2, dev.
set -u
P=$(cd "$(dirname "$0")" && pwd)
O=/workspace/output/fw
mkdir -p $O
rc=0
for role in "$@"; do
  d=/workspace/build/$role
  net=("-DEXTRA_DTC_OVERLAY_FILE=$P/gw/app.overlay;$P/fixed-link.overlay")
  case $role in
    gw) board=stm32f746g_disco; app=$P/gw; args=("${net[@]}") ;;
    gw-ctx2) board=stm32f746g_disco; app=$P/gw; args=("${net[@]}" -DCONFIG_NET_MAX_CONTEXTS=2) ;;
    gw-conn2) board=stm32f746g_disco; app=$P/gw; args=("${net[@]}" -DCONFIG_NET_MAX_CONN=2) ;;
    gw-poll2) board=stm32f746g_disco; app=$P/gw; args=("${net[@]}" -DCONFIG_ZVFS_POLL_MAX=2) ;;
    c1|c2) board=stm32f746g_disco; app=$P/client
      args=("-DEXTRA_DTC_OVERLAY_FILE=$P/client/$role.overlay;$P/fixed-link.overlay" -DAPP_ID=${role#c}) ;;
    dev) board=stm32f4_disco; app=$P/device; args=("-DEXTRA_DTC_OVERLAY_FILE=$P/device/app.overlay") ;;
    *) echo "unknown role $role"; exit 2 ;;
  esac
  if ! west build -p always -b $board -d $d $app -- "${args[@]}" > $O/build-$role.log 2>&1; then
    echo "BUILD_FAIL $role"
    grep -n -i -m12 "error\|undefined\|warning: .*CONFIG\|aborting" $O/build-$role.log
    rc=1
    continue
  fi
  strip=$(sed -n 's/^CMAKE_STRIP:FILEPATH=//p' $d/CMakeCache.txt)
  "$strip" --strip-debug -o $O/$role.elf $d/zephyr/zephyr.elf  # keep symbols: Renode needs them to find the vector table
  grep -E "^CONFIG_(NET_MAX_CONTEXTS|NET_MAX_CONN|ZVFS_POLL_MAX|ZVFS_OPEN_MAX|NET_SOCKETS_POLL_MAX|NET_TCP_BACKLOG_SIZE|NET_TCP_TIME_WAIT_DELAY|NET_PKT_RX_COUNT|NET_PKT_TX_COUNT|NET_BUF_RX_COUNT|NET_BUF_TX_COUNT|NET_TCP_MAX_SEND_WINDOW_SIZE|NET_TCP_MAX_RECV_WINDOW_SIZE)=" \
    $d/zephyr/.config > $O/$role.config
  echo "BUILD_OK $role elf=$(stat -c %s $O/$role.elf)"
done
exit $rc
