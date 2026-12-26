#!/bin/bash
# Build the three Zephyr images once, then run one Renode run per seed.
#   bash trusted/tools/run_cluster.sh "SEED..." LEVEL [GW_APP_DIR]
# GW_APP_DIR is the gateway's application (default: the smoke gateway), or a participant's tree
# without a CMakeLists.txt (accepted/poll_200): given/ is then copied over it, as the platform does.
# A seed may be given twice:
# its second run goes to s<seed>b and both are compared byte for byte.
# Runs inside the lab container with the tree at /work; everything lands in /workspace/output.
set -u
SEEDS=${1:?usage: run_cluster.sh "SEED..." LEVEL [GW_APP_DIR]}
LEVEL=${2:-1}
GW_APP=${3:-trusted/smoke/gw}
cd "$(dirname "$0")/../.." || exit 1
ROOT=$PWD
OUT=${CG_OUT:-/workspace/output}
BUILD=${CG_BUILD:-/tmp/cg_build}
export PYTHONPATH=/opt/labkit:${PYTHONPATH:-}
mkdir -p "$OUT/fw" "$BUILD"

GW_SRC=$ROOT/$GW_APP
if [ ! -f "$GW_SRC/CMakeLists.txt" ]; then # a participant's tree: the given files replace its own
  # not under a name that starts like a build directory: west's pristine step refuses that
  rm -rf "$BUILD/app_tree" && mkdir -p "$BUILD/app_tree" && cp -r "$GW_SRC/." "$BUILD/app_tree/" \
    && cp -r "$ROOT/given/." "$BUILD/app_tree/" || exit 1
  GW_SRC=$BUILD/app_tree
fi

build() { # name, board, application directory, cmake arguments
  local name=$1 board=$2 app=$3 start=$SECONDS strip
  shift 3
  if ! west build -p always -b "$board" -d "$BUILD/$name" "$app" -- "$@" > "$OUT/fw/build-$name.log" 2>&1; then
    echo "BUILD_FAIL $name"; grep -n -i -m20 "error\|undefined\|aborting\|warning" "$OUT/fw/build-$name.log"; exit 1
  fi
  strip=$(sed -n 's/^CMAKE_STRIP:FILEPATH=//p' "$BUILD/$name/CMakeCache.txt")
  "$strip" --strip-debug -o "$OUT/fw/$name.elf" "$BUILD/$name/zephyr/zephyr.elf" # symbols stay
  cp "$BUILD/$name/zephyr/.config" "$OUT/fw/$name.config"
  echo "BUILD_OK $name seconds=$((SECONDS - start))"
}

build client stm32f746g_disco "$ROOT/trusted/node/client" \
  "-DEXTRA_DTC_OVERLAY_FILE=$ROOT/trusted/node/client/app.overlay"
build device stm32f4_disco "$ROOT/trusted/node/device" \
  "-DEXTRA_DTC_OVERLAY_FILE=$ROOT/trusted/node/device/app.overlay"
build gw stm32f746g_disco "$GW_SRC" \
  "-DEXTRA_DTC_OVERLAY_FILE=$GW_SRC/app.overlay;$ROOT/trusted/renode/fixed-link.overlay"
for f in client device gw; do grep -h -i "warning:" "$OUT/fw/build-$f.log" | head -5 | sed "s/^/WARN $f: /"; done
grep -E "^CONFIG_(NET_MAX_CONTEXTS|NET_MAX_CONN|ZVFS_POLL_MAX|ZVFS_OPEN_MAX|NET_SOCKETS_POLL_MAX|NET_TCP_BACKLOG_SIZE|NET_TCP_TIME_WAIT_DELAY|NET_PKT_RX_COUNT|NET_PKT_TX_COUNT|NET_BUF_RX_COUNT|NET_BUF_TX_COUNT|NET_BUF_DATA_SIZE|NET_TCP_MAX_SEND_WINDOW_SIZE|NET_TCP_MAX_RECV_WINDOW_SIZE|NET_TCP_RETRY_COUNT)=" \
  "$OUT/fw/gw.config" | sed 's/^/GWCONFIG /'
( cd "$OUT/fw" && sha256sum client.elf device.elf gw.elf )

rc=0
ran=" "
for seed in $SEEDS; do
  out="$OUT/s$seed"
  case $ran in *" $seed "*) out="$OUT/s${seed}b" ;; esac
  ran="$ran$seed "
  if ! python3 trusted/tools/gen_resc.py --seed "$seed" --level "$LEVEL" --out "$out" \
        --gw-elf "$OUT/fw/gw.elf" --client-elf "$OUT/fw/client.elf" --device-elf "$OUT/fw/device.elf" > /dev/null; then
    echo "GEN_FAIL seed=$seed"; exit 1
  fi
  run=0
  python3 -P -m labkit.resc run "$out/run.resc" "$out/renode.log" --timeout 900 --out "$out/run.json" || run=$?
  [ "$run" -eq 0 ] || rc=$run
  echo "RENODE seed=$seed rc=$run $(tr -d '\n ' < "$out/run.json")"
  echo "METER seed=$seed $(tr '\n' ' ' < "$out/meter.txt" 2>/dev/null)"
  for n in scada panel fridge rack gw; do
    echo "LAST seed=$seed $n lines=$(wc -l < "$out/$n.log" 2>/dev/null) $(tail -n1 "$out/$n.log" 2>/dev/null | cut -c1-200)"
  done
  grep -h -m3 "PLANERR" "$out"/*.log
  grep -m5 -i "\[error\]" "$out/renode.log"
  python3 trusted/tools/check_smoke.py "$out" > "$out/check.txt" 2>&1 || echo "CHECK_FAIL seed=$seed"
  cat "$out/check.txt"
  if [ "$out" != "$OUT/s$seed" ]; then
    for f in scada.log panel.log fridge.log rack.log gw.log frames.txt; do
      if cmp -s "$OUT/s$seed/$f" "$out/$f"; then echo "CMP seed=$seed same $f $(wc -l < "$out/$f")";
      else echo "CMP seed=$seed DIFFERENT $f"; cmp "$OUT/s$seed/$f" "$out/$f"; fi
    done
  fi
done
exit "$rc"
