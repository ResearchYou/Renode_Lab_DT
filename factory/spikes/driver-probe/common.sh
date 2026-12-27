# shellcheck shell=bash
# Shared by q1.sh..q7.sh: build one firmware variant in /tmp/b and print a banner.
mkbuild() {
  local t="$1"; shift
  rm -rf /tmp/b
  echo "BUILD test=$t $*"
  if ! west build -p always -b stm32f4_disco -d /tmp/b fw -- -DAPP_TEST="$t" "$@" > /workspace/output/build.log 2>&1; then
    tail -60 /workspace/output/build.log
    exit 1
  fi
  echo "BUILD_OK $(stat -c %s /tmp/b/zephyr/zephyr.elf) bytes"
}
runrenode() {
  local name="$1" resc="$2" limit="${3:-120}"
  local t0 t1 rc
  t0=$(date +%s.%N)
  timeout "$limit" renode --disable-xwt --console -e "include @/work/p/$resc" > "/workspace/output/renode_$name.log" 2>&1 < /dev/null
  rc=$?
  t1=$(date +%s.%N)
  echo "RENODE $name rc=$rc wall=$(awk -v a="$t0" -v b="$t1" 'BEGIN{printf "%.2f", b-a}')"
  grep -i -E "error|exception|could not|PROBE" "/workspace/output/renode_$name.log" | head -10
}
