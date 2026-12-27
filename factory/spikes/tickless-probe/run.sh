#!/bin/bash
# Tickless probe (sk01): bash /work/p/run.sh <group>
# groups: q1 q2 q3 q4 q5 q5run1 q5run2 q6 core rest q14 q5short q5mem all
set -u
cd /work/p
. /work/p/common.sh

q1() {
  mkbuild 1 y; mkbuild 1 n
  runrenode q1_y q1_y.resc; cp "$OUT/model_q1.log" "$OUT/model_q1_y.log"
  runrenode q1_n q1_n.resc; cp "$OUT/model_q1.log" "$OUT/model_q1_n.log"
  echo "== Q1 tickless=y"; grep -E "CKPT|INIT" "$OUT/model_q1_y.log" | tail -4
  echo "== Q1 tickless=n"; grep -E "CKPT|INIT" "$OUT/model_q1_n.log" | tail -4
}

q2() {
  mkbuild 2 y; mkbuild 2 n
  runrenode q2_y q2_y.resc; cp "$OUT/model_q1.log" /dev/null 2>/dev/null || true; cp "$OUT/model_q2.log" "$OUT/model_q2_y.log"
  runrenode q2_n q2_n.resc; cp "$OUT/model_q2.log" "$OUT/model_q2_n.log"
  echo "== Q2 tickless=y lines=$(wc -l < "$OUT/model_q2_y.log" 2>/dev/null)"; grep -c " RX " "$OUT/model_q2_y.log" 2>/dev/null
  echo "== Q2 tickless=n lines=$(wc -l < "$OUT/model_q2_n.log" 2>/dev/null)"; grep -c " RX " "$OUT/model_q2_n.log" 2>/dev/null
}

q3() {
  mkbuild 3 y; mkbuild 3 n
  runrenode q3_y q3_y.resc; cp "$OUT/model_q3.log" "$OUT/model_q3_y.log"
  runrenode q3_n q3_n.resc; cp "$OUT/model_q3.log" "$OUT/model_q3_n.log"
  echo "== Q3 tickless=y"; grep " READ " "$OUT/model_q3_y.log" | head -3; grep -c " READ " "$OUT/model_q3_y.log"
  echo "== Q3 tickless=n"; grep " READ " "$OUT/model_q3_n.log" | head -3; grep -c " READ " "$OUT/model_q3_n.log"
}

q4() {
  mkbuild 4 y; mkbuild 4 n
  runrenode q4_y q4_y.resc; cp "$OUT/model_q4.log" "$OUT/model_q4_y.log"
  runrenode q4_n q4_n.resc; cp "$OUT/model_q4.log" "$OUT/model_q4_n.log"
  echo "== Q4 tickless=y"; grep " RX " "$OUT/model_q4_y.log" | head -4; grep -c " RX " "$OUT/model_q4_y.log"
  echo "== Q4 tickless=n"; grep " RX " "$OUT/model_q4_n.log" | head -4; grep -c " RX " "$OUT/model_q4_n.log"
}

q5one() {
  local m="$1" r="$2" lim="$3"
  cp "/tmp/b_m$([ "$m" = a ] && echo 2 || ([ "$m" = b ] && echo 5 || echo 6))_y/zephyr/zephyr.elf" /tmp/cur.elf
  runrenode "q5${m}_$r" q5.resc "$lim"
  cp "$OUT/model_q5.log" "$OUT/model_q5${m}_$r.log"
  echo "== Q5$m $r"
  grep " CKPT " "$OUT/model_q5${m}_$r.log" | tail -2
}

q5set() {
  local r="$1"
  q5one a "$r" 300
  q5one b "$r" 700
  q5one c "$r" 300
}

q5() {
  mkbuild 2 y; mkbuild 5 y; mkbuild 6 y
  q5set r1
  q5set r2
}

# sk01b: the three Q5 firmwares. b (k_yield) runs 1 and 2 virtual s, last: the pods that gave
# it 20 s (sk01-q5) and 5 s (sk01b-q5) were OOMKilled.
q5short() {
  grep -n "ticks + 1\|dticks = " /opt/zephyrproject/zephyr/kernel/timeout.c
  mkbuild 2 y; mkbuild 5 y; mkbuild 6 y
  q5row a r1 2 q5.resc; q5row c r1 6 q5.resc; q5row c r2 6 q5.resc
  q5row b r1 5 q5b1.resc; q5row b r2 5 q5b1.resc
  cmp "$OUT/model_q5c_r1.log" "$OUT/model_q5c_r2.log" && echo "CMP q5c r1 r2: identical" || echo "CMP q5c r1 r2: DIFFER"
  cmp "$OUT/model_q5b_r1.log" "$OUT/model_q5b_r2.log" && echo "CMP q5b r1 r2: identical" || echo "CMP q5b r1 r2: DIFFER"
  q5row b r3 5 q5b2.resc
}

q5row() {
  local m="$1" r="$2" mode="$3" resc="$4"
  rm -f "$OUT/model_q5.log"
  cp "/tmp/b_m${mode}_y/zephyr/zephyr.elf" /tmp/cur.elf
  runrenode "q5${m}_$r" "$resc" 900
  cp "$OUT/model_q5.log" "$OUT/model_q5${m}_$r.log"
  echo "== Q5$m $r renode_log_bytes=$(stat -c %s "$OUT/renode_q5${m}_$r.log")"
  grep -E " CKPT t=(1|2|5|10|15|20)000000 " "$OUT/model_q5${m}_$r.log"
}

# Is the k_yield poller's memory growth the model's own? 2.2 virtual s without the sampler,
# then also without the USART2 hooks (compare the max RSS with q5b_r3 of sk01b-q5b).
q5mem() {
  mkbuild 5 y
  q5row b nosample 5 q5m_nosample.resc
  q5row b bare 5 q5m_bare.resc
}

q6() {
  if [ ! -x /tmp/b_m2_y/zephyr/zephyr.elf ]; then mkbuild 2 y; fi
  runrenode q6_a q6.resc 600; cp "$OUT/model_q6.log" "$OUT/model_q6_a.log"
  runrenode q6_b q6.resc 600; cp "$OUT/model_q6.log" "$OUT/model_q6_b.log"
  cmp "$OUT/model_q6_a.log" "$OUT/model_q6_b.log" && echo "CMP q6 a b: identical" || echo "CMP q6 a b: DIFFER"
  echo "== Q6 lines=$(wc -l < "$OUT/model_q6_a.log")"; tail -3 "$OUT/model_q6_a.log"
}

case "${1:-all}" in
  q1) q1 ;;
  q2) q2 ;;
  q3) q3 ;;
  q4) q4 ;;
  q5) q5 ;;
  q5run1) mkbuild 2 y; mkbuild 5 y; mkbuild 6 y; q5set r1 ;;
  q5run2) mkbuild 2 y; mkbuild 5 y; mkbuild 6 y; q5set r2 ;;
  q6) q6 ;;
  q14) q1; q4 ;;
  q5short) q5short ;;
  q5mem) q5mem ;;
  core) q1; q2; q3; q4; q6 ;;
  rest) q2; q3; q6 ;;
  all) q1; q2; q3; q4; q5; q6 ;;
  *) echo "unknown group $1"; exit 2 ;;
esac
echo "DONE group=${1:-all}"