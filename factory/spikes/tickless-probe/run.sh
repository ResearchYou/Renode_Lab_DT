#!/bin/bash
# Tickless probe (sk01): bash /work/p/run.sh <group>
# groups: q1 q2 q3 q4 q5 q5run1 q5run2 q6 core all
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

q5set() {
  local r="$1"
  runrenode "q5a_$r" q5.resc; cp "$OUT/model_q5.log" "$OUT/model_q5a_$r.log"
  runrenode "q5b_$r" q5.resc; cp "$OUT/model_q5.log" "$OUT/model_q5b_$r.log"
  runrenode "q5c_$r" q5.resc; cp "$OUT/model_q5.log" "$OUT/model_q5c_$r.log"
  for m in a b c; do echo "== Q5$m $r"; grep " CKPT " "$OUT/model_q5${m}_${r}.log" | tail -2; done
}

q5() {
  mkbuild 2 y; mkbuild 5 y; mkbuild 6 y
  q5set r1
  q5set r2
}

q6() {
  mkbuild 2 y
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
  q5run1) mkbuild 2 y; mkbuild 5 y; runrenode q5a_r1 q5.resc; cp "$OUT/model_q5.log" "$OUT/model_q5a_r1.log"; runrenode q5b_r1 q5.resc; cp "$OUT/model_q5.log" "$OUT/model_q5b_r1.log"; runrenode q5c_r1 q5.resc; cp "$OUT/model_q5.log" "$OUT/model_q5c_r1.log" ;;
  q5run2) mkbuild 2 y; mkbuild 5 y; runrenode q5a_r2 q5.resc; cp "$OUT/model_q5.log" "$OUT/model_q5a_r2.log"; runrenode q5b_r2 q5.resc; cp "$OUT/model_q5.log" "$OUT/model_q5b_r2.log"; runrenode q5c_r2 q5.resc; cp "$OUT/model_q5.log" "$OUT/model_q5c_r2.log" ;;
  q6) q6 ;;
  core) q1; q2; q3; q4; q6 ;;
  all) q1; q2; q3; q4; q5; q6 ;;
  *) echo "unknown group $1"; exit 2 ;;
esac
echo "DONE group=${1:-all}"