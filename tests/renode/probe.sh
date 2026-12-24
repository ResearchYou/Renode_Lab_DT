#!/bin/bash
# Runs in the base image with pack.sh's directory at /work/t. Answers, in this order:
#   1. Does PowerCutBench.cs load and cut the power at an exact flash operation? (level 4)
#   2. Do the level 3 evidence formats still parse on Renode 1.16.1?
#   3. How far does the CPU run on after a cut asked for by a Python hook? (hook_cut.resc)
# Everything is graded by the real entrypoint. The last lines are the summary.
T=/work/t OUT=/work/out
mkdir -p /workspace/scripts /workspace/output $OUT
cp -R $T/harness /workspace/harness
cp $T/entrypoint.sh /workspace/scripts/
chown -R root:root /workspace && chmod -R go-w /workspace && chmod -R go-rwx /workspace/harness

graded() { # name level tree expected-failures
    rm -rf /workspace/firmware && cp -R "$T/$3" /workspace/firmware
    echo "== $1"
    LAB_LEVEL=$2 YK_SEED=${SEED:-7} bash /workspace/scripts/entrypoint.sh >"$OUT/$1.txt" 2>&1
    local code=$? failed
    cp -R /workspace/output "$OUT/$1"
    failed=$(python3 $T/failed.py "$OUT/$1/results.json" 2>&1)
    [ "${failed%% *}" = "$4" ] && say=OK || say=DIFF
    echo "$say $1 exit=$code failed=$failed" | tee -a $OUT/summary.txt
    [ $say = OK ] || tail -40 "$OUT/$1.txt"
    [ $code = 3 ] && grep -iE 'error|exception' "$OUT/$1/console.log" | head -20
}
L3=flash_program,flash_wear,low_nonce_not_full,replay_distance_2,replay_in_window,replay_same_seq,replay_stale,ring_order,state_in_flash
graded l4-reference 4 reference-l4 -
graded l4-starter 4 firmware-l4 always_a_copy,cut_in_erase,cut_twice
graded l3-reference 3 reference -
graded l3-starter 3 firmware $L3
grep -h '^POWER_ON' $OUT/l4-reference/bench.log | sort | uniq -c | tee -a $OUT/summary.txt
sed -n '/YK-FLASH-BEGIN 1/,+3p' $OUT/l3-reference/console.log | cut -c1-160
head -3 $OUT/l3-reference/flash_cr.log

# The other way to cut: a hook on FLASH_CR that asks for a reset, on Renode's own flash.
rm -rf /tmp/hook && mkdir /tmp/hook
python3 -P -c 'import sys; sys.path.insert(0, "/workspace/harness")
from pathlib import Path
import token_script as t
t.write_run(7, Path("/tmp/hook"))'
make -C /workspace/firmware clean >/dev/null 2>&1
rm -rf /tmp/hookfw && cp -R $T/reference /tmp/hookfw && make -C /tmp/hookfw BUILDDIR=build >/dev/null
cp /tmp/hookfw/build/token.elf /tmp/hook/
timeout 200 renode --disable-xwt --console $T/hook_cut.resc >$OUT/hook.txt 2>&1 </dev/null
echo "hook variant: renode exit $?" | tee -a $OUT/summary.txt
cp /tmp/hook/cut.log $OUT/ 2>/dev/null
tail -5 $OUT/cut.log
echo "== summary"; cat $OUT/summary.txt
