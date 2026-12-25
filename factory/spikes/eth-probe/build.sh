#!/bin/bash
# build.sh <role>...   roles: server client noise
set -u
cd /work/p
mkdir -p /workspace/build /workspace/output
rc=0
for role in "$@"; do
  case "$role" in
    server) num=0 ;;
    client) num=1 ;;
    noise)  num=2 ;;
    *) echo "unknown role $role"; exit 2 ;;
  esac
  log=/workspace/output/build-$role.log
  if west build -p always -b stm32f746g_disco -d /workspace/build/$role /work/p/node -- \
       -DAPP_ROLE=$num -DEXTRA_DTC_OVERLAY_FILE=/work/p/role-$role.overlay > "$log" 2>&1; then
    echo "BUILD_OK $role $(ls -l /workspace/build/$role/zephyr/zephyr.elf | awk '{print $5}') bytes"
  else
    echo "BUILD_FAIL $role"
    grep -n -i -m5 "error\|undefined\|not found\|No such" "$log" | head -20
    tail -40 "$log"
    rc=1
  fi
done
exit $rc
