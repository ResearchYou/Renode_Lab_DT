#!/bin/bash
# can.sh OUT : Zephyr's CAN suites against three models of the same controller (in the pod)
set -u; OUT=$1; mkdir -p "$OUT" /tmp/lab; cd "$(dirname "$0")"
printf 'stm32f4_disco\tcan/api\nstm32f4_disco\tcan/timing\n' > /tmp/lab/can.tsv
R=/opt/renode/platforms
board() {   # board NAME TYPE
  sed "s/CAN\.STMCAN/CAN.$2/g" $R/cpus/stm32f4.repl > /tmp/lab/$1-cpu.repl
  printf 'using "/tmp/lab/%s-cpu.repl"\n' "$1" > /tmp/lab/$1.repl
}
one() {     # one NAME TYPE [MODEL.cs] [monitor line]
  board $1 $2; a=()
  [ -n "${3:-}" ] && { echo "include @$PWD/$3" > /tmp/lab/$1.pre; a+=(--prelude /tmp/lab/$1.pre); }
  # stock's INAK workaround, for both controllers (the board's canbus is can2)
  [ -n "${4:-}" ] && a+=(--post "sysbus WriteDoubleWord 0x40006400 0x10000" --post "sysbus WriteDoubleWord 0x40006800 0x10000")
  python3 run_oracle.py /tmp/lab/can.tsv "$OUT/$1" --jobs 2 --repl "stm32f4_disco=@/tmp/lab/$1.repl" "${a[@]}"
}
one stock STMCAN
one stockhack STMCAN "" hack
one timed TimedSTMCAN models/TimedCAN.cs
[ -e models/LabSTMCAN.cs ] && one lab LabSTMCAN models/LabSTMCAN.cs hack
true
