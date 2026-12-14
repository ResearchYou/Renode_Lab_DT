# q1probe: Q1 identity. n1 gets n0's role word; machine reset at 0.5 s in three
# ways, then n1's word is read back out of its memory. Expect 0x0000000A twice.
set -uo pipefail
cp -r /work /tmp/p; cd /tmp/p || exit 1
west -q build -p always -b stm32f4_disco -d /tmp/b node > /tmp/b.log 2>&1 || { tail -5 /tmp/b.log; exit 1; }
for variant in reset sysbus_reset write; do
    dir=/tmp/r/q1-$variant
    PS_WORD_n1=0x0A python3 gen_resc.py --experiment base --quantum-us 100 --seconds 1 --stop 1.2 \
        --elf /tmp/b/zephyr/zephyr.elf --out-dir "$dir" || exit 1
    VARIANT=$variant python3 - <<'PY'
import os
p = '/tmp/r/q1-%s/spike.resc' % os.environ['VARIANT']
s = open(p).read()
s = s.replace('emulation RunFor "00:00:01.200000"\n', '''emulation RunFor "00:00:00.5"
mach set "n1"
python "print('WORD before', hex([m for m in emulationManager.CurrentEmulation.Machines if str(m) == 'n1'][0].SystemBus.ReadDoubleWord(0x080FC000)))"
machine Pause
VARIANT
machine Start
python "print('WORD after', hex([m for m in emulationManager.CurrentEmulation.Machines if str(m) == 'n1'][0].SystemBus.ReadDoubleWord(0x080FC000)))"
emulation RunFor "00:00:00.7"
''', 1)
s = s.replace('VARIANT', {'reset': 'machine Reset', 'sysbus_reset': 'sysbus Reset',
                          'write': 'sysbus WriteDoubleWord 0x080FC000 0x0000000A'}[os.environ['VARIANT']])
open(p, 'w').write(s)
PY
    sed -n '/RunFor "00:00:00.5"/,+6p' "$dir/spike.resc"
    s=$(date +%s.%N); timeout 900 renode --disable-xwt --console "$dir/spike.resc" > "$dir/out.txt" 2>&1
    echo "variant $variant rc=$? wall=$(echo "$(date +%s.%N) - $s" | bc)"
    sed 's/\x1b\[[0-9;]*m//g' "$dir/out.txt" | grep -E 'WORD|WARNING.*reset' | cut -c1-160
    echo "n1 BOOT lines: $(grep -c ' BOOT ' "$dir/n1.log"); roles: $(grep -o 'BOOT role=[0-9a-f]*' "$dir/n1.log" | paste -sd' ')"
done