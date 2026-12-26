#!/bin/bash
# Shared build/run helpers for tickless-probe (inside the cluster pod).
set -u
OUT=/workspace/output
mkdir -p "$OUT"

mkbuild() {
  local mode="$1" tick="$2"
  local dir="/tmp/b_m${mode}_${tick}"
  rm -rf "$dir"
  echo "BUILD mode=$mode tickless=$tick"
  if ! west build -p always -b stm32f4_disco -d "$dir" fw -- \
        -DAPP_MODE="$mode" -DEXTRA_CONF_FILE="/work/p/conf/tickless_${tick}.conf" > "$OUT/build_m${mode}_${tick}.log" 2>&1; then
    tail -40 "$OUT/build_m${mode}_${tick}.log"
    exit 1
  fi
  echo "BUILD_OK mode=$mode tickless=$tick $(stat -c %s "$dir/zephyr/zephyr.elf") bytes"
}

runrenode() {
  local name="$1" resc="$2" limit="${3:-300}"
  local t0 t1 rc
  t0=$(date +%s.%N)
  timeout "$limit" /usr/bin/time -v renode --disable-xwt --console -e "include @/work/p/$resc" \
      > "$OUT/renode_${name}.log" 2> "$OUT/time_${name}.txt" < /dev/null
  rc=$?
  t1=$(date +%s.%N)
  awk -v a="$t0" -v b="$t1" -v n="$name" -v r="$rc" \
      'BEGIN{printf "RENODE %s rc=%d wall=%.2f\n", n, r, b-a}'
  grep -E "Elapsed \(wall clock\)|Maximum resident" "$OUT/time_${name}.txt" || true
  grep -i -E "error|exception|could not|PEER" "$OUT/renode_${name}.log" | head -8 || true
}