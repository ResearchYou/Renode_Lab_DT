# resume20: question runs on tree /work, elapsed wall seconds per machine
# (reviewer's pc_probe.sh without the PC sampling, which took 10x clock time).
# PS_BREAK=1 stops the machines after every second, so the loop thread's guest
# code can be sampled from the monitor ("Counters" are not printed by this build).
set -uo pipefail
cp -r /work /tmp/p; cd /tmp/p || exit 1
west -q build -p always -b stm32f4_disco -d /tmp/b node > /tmp/b.log 2>&1 || { grep -E 'error' /tmp/b.log | head; tail -5 /tmp/b.log; exit 1; }
t_us() { local f=$1; grep -m1 -o 't_us=[0-9]*' "$f" | cut -d= -f2; }
t_tx() { local f=$1; grep -m1 -o 't_tx_us=[0-9]*' "$f" | cut -d= -f2; }

# Q1: one second; Q4, Q5: five seconds. Q1 gives n1 n0's role word, so a reset
# must bring back the same word n0 booted with.
python3 gen_resc.py --experiment identity --quantum-us 100 --seconds 1 --stop 1.2 --halt-at 0.5 \
    --elf /tmp/b/zephyr/zephyr.elf --out-dir /tmp/r/q1 || exit 1
PS_WORD_n1=10 python3 gen_resc.py --experiment base --quantum-us 100 --seconds 5 --stop 6 \
    --elf /tmp/b/zephyr/zephyr.elf --out-dir /tmp/r/q45 || exit 1
echo "Q1 role words: $(grep -o 'n[01] -> 0x[0-9A-F]*' /tmp/r/q1/spike.resc | head -2 | paste -sd' ')"

wall() { local s; s=$(date +%s.%N); timeout 2500 renode --disable-xwt --console "$1" > "$2/out.txt" 2>&1; echo "renode rc=$? wall=$(echo "$(date +%s.%N) - $s" | bc)"; }
if [ "${PS_BREAK:-0}" = 1 ]; then
    # monitor.py's global "sys" is shadowed by the device named sysbus, so the
    # machines are reached through emulationManager; a RunFor also drops the
    # next script line, and mc_if() runs the rest of the sample in one line.
    python3 - <<'PY'
import re
p = '/tmp/r/q45/spike.resc'
s = open(p).read()
m = re.search(r'emulation RunFor "[^"]+"\n', s)
steps = ''
for sec in range(1, 6):
    steps += ('emulation RunFor "00:00:01"\nmach set "n3"\n'
              "python \"mc_if(True, 'machine Pause' + chr(10) + 'sysbus.cpu PC' + chr(10) + X\"\n"
              'echo "LOOPPC %d"\n' % sec)
open(p, 'w').write(s[:m.start()] + steps + s[m.end():])
PY
python3 - <<'PY'
import re
p = '/tmp/r/q1/spike.resc'
s = open(p).read()
m = re.search(r'emulation RunFor "[^"]+"\n', s)
s = s[:m.start()] + '''emulation RunFor "00:00:00.5"
mach set "n1"
python "mc_if(True, 'machine Pause' + chr(10) + 'machine Reset' + chr(10) + X"
emulation RunFor "00:00:00.7"
''' + s[m.end():]
open(p, 'w').write(s)
PY
fi
wall /tmp/r/q1/spike.resc /tmp/r/q1
grep ' BOOT \| START \| END ' /tmp/r/q1/n1.log | head -5
echo "Q1 n1 reset at 0.5 s"
grep -m1 -i 'reset' /tmp/r/q1/out.txt || echo "Q1 no Reset line in the monitor output"
echo "Q1 n1 BOOT lines: $(grep -c ' BOOT ' /tmp/r/q1/n1.log)"
grep ' BOOT ' /tmp/r/q1/n1.log
echo "Q1 n1 END line: $(grep ' END ' /tmp/r/q1/n1.log)"

wall /tmp/r/q45/spike.resc /tmp/r/q45
echo "Q4 n2 LOAD busy_us=... lines:"; grep ' LOAD busy_us' /tmp/r/q45/n2.log
echo "Q4 STEP_LATE lines: $(grep -c ' STEP_LATE ' /tmp/r/q45/n2.log)"
echo "Q5 n3 FWD lines: $(grep -c ' FWD ' /tmp/r/q45/n3.log)"
python3 - /tmp/r/q45/n3.log <<'PY'
import re, sys
hops = []
for line in open(sys.argv[1]):
    t = re.search(r"t_us=(\d+) FWD .*rx_last_byte_us=(\d+)", line)
    if t:
        hops.append(int(t[1]) - int(t[2]))
hops.sort()
print("Q5 hop us count/p50/p99/max:", len(hops), hops[len(hops) // 2] if hops else None,
      hops[min(len(hops) - 1, int(0.99 * len(hops)))] if hops else None, hops[-1] if hops else None)
PY
sed 's/\x1b\[[0-9;]*m//g' /tmp/r/q45/out.txt | tr -d '\r' | awk '/^LOOPPC/{tag=$0; next} /^0x/{print tag, $1, $2, $3; tag=""}' | head
for f in /tmp/r/q1/n*.log /tmp/r/q45/n*.log; do printf '%s lines=%s ' "$f" "$(grep -c . "$f")"; done; echo
echo "non existing peripheral warnings: $(cat /tmp/r/q1/out.txt /tmp/r/q45/out.txt | grep -c 'non existing peripheral')"
echo "FATAL: $(cat /tmp/r/q1/n*.log /tmp/r/q45/n*.log | grep -c FATAL)"