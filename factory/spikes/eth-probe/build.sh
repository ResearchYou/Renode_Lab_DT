#!/bin/bash
# build.sh <role>...   roles: server client noise
# Tries candidate random-generator Kconfig lines until one builds (Zephyr 4.4 TCP needs sys_rand_get).
set -u
cd /work/p
mkdir -p /workspace/build /workspace/output
CANDIDATES=(
  "CONFIG_TEST_RANDOM_GENERATOR=y"
  "CONFIG_RANDOM_GENERATOR=y"
  "CONFIG_RANDOM_GENERATOR_TEST=y"
  "CONFIG_RNG=y"
  "CONFIG_ENTROPY_GENERATOR=y"
  "CONFIG_CSPRING_ENABLED=y"
  "CONFIG_RANDOM=y"
  "CONFIG_SYS_RAND=y"
)
roles=("$@")

role_num() {
  case "$1" in
    server) echo 0 ;;
    client) echo 1 ;;
    noise)  echo 2 ;;
    *) return 1 ;;
  esac
}

build_one() {
  role="$1"; src="$2"; dir="$3"; log="$4"
  num=$(role_num "$role") || return 2
  if west build -p always -b stm32f746g_disco -d "$dir" "$src" -- \
       -DAPP_ROLE=$num -DEXTRA_DTC_OVERLAY_FILE=/work/p/role-$role.overlay > "$log" 2>&1; then
    return 0
  fi
  return 1
}

winner_src=""
if [ -f /workspace/winner_src ]; then
  winner_src=$(cat /workspace/winner_src)
fi
if [ -z "$winner_src" ]; then
  idx=0
  for cand in "${CANDIDATES[@]}"; do
    rm -rf /workspace/node_try
    cp -a /work/p/node /workspace/node_try
    echo "$cand" >> /workspace/node_try/prj.conf
    log=/workspace/output/build-config-$idx.log
    echo "TRY_CONFIG $idx $cand"
    if build_one server /workspace/node_try /workspace/build/try "$log"; then
      echo "CONFIG_OK $idx $cand"
      winner_src=/workspace/node_try
      echo "$winner_src" > /workspace/winner_src
      echo "$cand" > /workspace/winner_cand
      rm -rf /workspace/build/server
      mv /workspace/build/try /workspace/build/server
      break
    fi
    if grep -q "undefined reference to .z_impl_sys_rand_get" "$log"; then
      echo "CONFIG_LINK_FAIL $idx $cand"
    else
      echo "CONFIG_KCONFIG_OR_BUILD_FAIL $idx $cand"
      grep -n -i -m4 "warning: attempt\|error:\|undefined reference" "$log" | head -8
    fi
    idx=$((idx+1))
  done
  if [ -z "$winner_src" ]; then
    echo "FALLBACK trying APP_RAND_STUB=1 with original prj.conf"
    rm -rf /workspace/node_try
    cp -a /work/p/node /workspace/node_try
    num=$(role_num server)
    if west build -p always -b stm32f746g_disco -d /workspace/build/try /workspace/node_try -- \
         -DAPP_ROLE=$num -DAPP_RAND_STUB=1 -DEXTRA_DTC_OVERLAY_FILE=/work/p/role-server.overlay > /workspace/output/build-stub.log 2>&1; then
      echo "CONFIG_OK stub"
      winner_src=/workspace/node_try
      echo "$winner_src" > /workspace/winner_src
      echo "stub" > /workspace/winner_cand
      rm -rf /workspace/build/server
      mv /workspace/build/try /workspace/build/server
    else
      echo "BUILD_FAIL no random config worked and stub failed"
      grep -n -i -m8 "error\|undefined reference" /workspace/output/build-stub.log | head -12
      find /workspace/build -name random.h -path "*syscalls*" -exec cp {} /workspace/output/ 2>/dev/null
      exit 1
    fi
  fi
fi
echo "USING cfg src=$winner_src cand=$(cat /workspace/winner_cand 2>/dev/null)"

rc=0
for role in "${roles[@]}"; do
  if [ "$role" = "server" ] && [ -f /workspace/build/server/zephyr/zephyr.elf ]; then
    echo "BUILD_OK server $(stat -c %s /workspace/build/server/zephyr/zephyr.elf) bytes"
    continue
  fi
  rm -rf /workspace/build/$role
  log=/workspace/output/build-$role.log
  if build_one "$role" "$winner_src" /workspace/build/$role "$log"; then
    echo "BUILD_OK $role $(stat -c %s /workspace/build/$role/zephyr/zephyr.elf) bytes"
  else
    echo "BUILD_FAIL $role"
    grep -n -i -m5 "error\|undefined\|not found\|No such" "$log" | head -20
    tail -40 "$log"
    rc=1
  fi
done
exit $rc
