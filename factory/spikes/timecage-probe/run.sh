#!/bin/bash
# TimeCage probe (sk03) one-pod scripts.
#   bash /work/p/run.sh pod1   Q1 (3 quanta, 100 us twice), Q3 10 v s, Q4 preempt, Q4 same prio
#   bash /work/p/run.sh pod2   Q1 100 us again (cross-pod cmp), Q3 30 v s
set -u
mkdir -p /workspace/output
cd /work/p

mkbuild() {
  local tag="$1"; shift
  rm -rf /tmp/b
  echo "BUILD $tag $*"
  if ! west build -p always -b stm32f4_disco -d /tmp/b fw -- "$@" > "/workspace/output/build_$tag.log" 2>&1; then
    tail -60 "/workspace/output/build_$tag.log"
    exit 1
  fi
  echo "BUILD_OK $tag $(stat -c %s /tmp/b/zephyr/zephyr.elf) bytes"
}

runrenode() {
  local name="$1" resc="$2" limit="${3:-180}" timed="${4:-0}"
  local t0 t1 rc
  t0=$(date +%s.%N)
  if [ "$timed" = 1 ]; then
    /usr/bin/time -v -o "/workspace/output/time_$name.txt" \
      timeout "$limit" renode --disable-xwt --console -e "include @/work/p/$resc" \
      > "/workspace/output/renode_$name.log" 2>&1 < /dev/null
  else
    timeout "$limit" renode --disable-xwt --console -e "include @/work/p/$resc" \
      > "/workspace/output/renode_$name.log" 2>&1 < /dev/null
  fi
  rc=$?
  t1=$(date +%s.%N)
  echo "RENODE $name rc=$rc wall=$(awk -v a="$t0" -v b="$t1" 'BEGIN{printf "%.2f", b-a}')"
  grep -i -E "error|exception|could not|PINLOG|SyncTime" "/workspace/output/renode_$name.log" | head -10
}

case "${1:-}" in
pod1)
  mkbuild q1 -DTC_MODE=1
  for n in q1_q100a q1_q100b q1_q10a q1_q1000a; do
    runrenode "$n" "$n.resc" 180
  done
  if cmp /workspace/output/pin_q1_q100a.log /workspace/output/pin_q1_q100b.log; then
    echo "CMP q1 a b: identical"
  else
    echo "CMP q1 a b: DIFFER"
  fi
  : > /workspace/output/analysis_q1.txt
  for n in q1_q100a q1_q10a q1_q1000a; do
    python3 analyze.py q1 "/workspace/output/pin_$n.log" >> /workspace/output/analysis_q1.txt
  done
  cat /workspace/output/analysis_q1.txt

  IT=$(python3 analyze.py calib /workspace/output/pin_q1_q100a.log)
  if ! [[ "$IT" =~ ^[0-9]+$ ]] || [ "$IT" -le 0 ]; then IT=33000; fi
  echo "CALIB iters_1ms=$IT"
  echo "$IT" > /workspace/output/calib.txt

  mkbuild q3 -DTC_MODE=2 -DTC_ITERS_1MS="$IT" -DTC_VSEC=10
  runrenode q3_10 q3_10.resc 300 1
  wc -l -c /workspace/output/pin_q3_10.log > /workspace/output/sizes.txt
  python3 analyze.py q3 /workspace/output/pin_q3_10.log > /workspace/output/analysis_q3_10.txt
  cat /workspace/output/analysis_q3_10.txt
  grep -E "Elapsed|Maximum resident" /workspace/output/time_q3_10.txt

  mkbuild q4_pre -DTC_MODE=2 -DTC_ITERS_1MS="$IT" -DTC_VSEC=10 -DTC_OVERRUN=1 -DTC_SAME_PRIO=0
  runrenode q4_pre_10 q4_pre_10.resc 300
  mkbuild q4_same -DTC_MODE=2 -DTC_ITERS_1MS="$IT" -DTC_VSEC=10 -DTC_OVERRUN=1 -DTC_SAME_PRIO=1
  runrenode q4_same_10 q4_same_10.resc 300
  python3 analyze.py q4 /workspace/output/pin_q4_pre_10.log --quote > /workspace/output/analysis_q4_pre_10.txt
  python3 analyze.py q4 /workspace/output/pin_q4_same_10.log --quote > /workspace/output/analysis_q4_same_10.txt
  python3 analyze.py q4pair /workspace/output/pin_q4_pre_10.log /workspace/output/pin_q4_same_10.log > /workspace/output/analysis_q4_pair.txt
  cat /workspace/output/analysis_q4_pair.txt
  echo "POD1 done"
  ;;
pod2)
  mkbuild q1 -DTC_MODE=1
  runrenode q1_q100p2 q1_q100p2.resc 180
  if cmp /work/p/pod1_ref_pin_q1_q100a.log /workspace/output/pin_q1_q100p2.log; then
    echo "CMP q1 pod1 pod2: identical"
  else
    echo "CMP q1 pod1 pod2: DIFFER"
  fi
  python3 analyze.py q1 /workspace/output/pin_q1_q100p2.log > /workspace/output/analysis_q1_p2.txt
  cat /workspace/output/analysis_q1_p2.txt
  IT=$(python3 analyze.py calib /workspace/output/pin_q1_q100p2.log)
  if ! [[ "$IT" =~ ^[0-9]+$ ]] || [ "$IT" -le 0 ]; then IT=33000; fi
  echo "CALIB iters_1ms=$IT"

  mkbuild q3 -DTC_MODE=2 -DTC_ITERS_1MS="$IT" -DTC_VSEC=10
  runrenode q3_10 q3_10.resc 300 1
  wc -l -c /workspace/output/pin_q3_10.log > /workspace/output/sizes_10.txt
  python3 analyze.py q3 /workspace/output/pin_q3_10.log > /workspace/output/analysis_q3_10.txt
  cat /workspace/output/analysis_q3_10.txt
  grep -E "Elapsed|Maximum resident" /workspace/output/time_q3_10.txt

  mkbuild q4_pre -DTC_MODE=2 -DTC_ITERS_1MS="$IT" -DTC_VSEC=10 -DTC_OVERRUN=1 -DTC_SAME_PRIO=0
  runrenode q4_pre_10 q4_pre_10.resc 300
  mkbuild q4_same -DTC_MODE=2 -DTC_ITERS_1MS="$IT" -DTC_VSEC=10 -DTC_OVERRUN=1 -DTC_SAME_PRIO=1
  runrenode q4_same_10 q4_same_10.resc 300
  python3 analyze.py q4 /workspace/output/pin_q4_pre_10.log --quote > /workspace/output/analysis_q4_pre_10.txt
  python3 analyze.py q4 /workspace/output/pin_q4_same_10.log --quote > /workspace/output/analysis_q4_same_10.txt
  python3 analyze.py q4pair /workspace/output/pin_q4_pre_10.log /workspace/output/pin_q4_same_10.log > /workspace/output/analysis_q4_pair.txt
  cat /workspace/output/analysis_q4_pair.txt

  mkbuild q3_30 -DTC_MODE=2 -DTC_ITERS_1MS="$IT" -DTC_VSEC=30
  runrenode q3_30 q3_30.resc 600 1
  wc -l -c /workspace/output/pin_q3_30.log > /workspace/output/sizes_30.txt
  python3 analyze.py q3 /workspace/output/pin_q3_30.log > /workspace/output/analysis_q3_30.txt
  cat /workspace/output/analysis_q3_30.txt
  grep -E "Elapsed|Maximum resident" /workspace/output/time_q3_30.txt
  echo "POD2 done"
  ;;
*)
  echo "usage: bash /work/p/run.sh pod1|pod2"
  exit 2
  ;;
esac