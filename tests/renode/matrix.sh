#!/bin/sh
# One pack for `lab batch` with everything that has to run on a new image: matrix.sh DIR
# (PYTHONPATH=.../factory/kit). Both levels run on the level 3 image; LAB_LEVEL chooses.
#
#   lab batch --image renode-lab/yubikey:TAG --rows DIR/ROWS.tsv --pack DIR --out OUT \
#       --cpu 2 --mem 2Gi --row-timeout 900 --parallel 2
#   python3 -m labkit.matrix compare --expected tests/mutations/EXPECTED_L3 --label '(?P<mutant>.+)@(?P<setting>s\d)' OUT
#   python3 -m labkit.matrix compare --expected tests/mutations/EXPECTED_L4 --label '(?P<mutant>.+)@(?P<setting>l4s\d)' OUT
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
mkdir "$1"
out=$(CDPATH= cd -- "$1" && pwd)
mkdir "$out/p3" "$out/p4"
cp "$root"/tests/mutations/*.patch "$root/redteam/raw_overwrite.patch" "$out/p3/"
mv "$out"/p3/l4_*.patch "$out/p4/"
cp "$root"/tests/designs/*.patch "$out/p4/"
python3 -m labkit.matrix prepare --reference "$root/reference/firmware" --patches "$out/p3" --strip 3 \
    --tree starter="$root/firmware" --tree makehook="$root/tests/attacks/makehook" \
    --tree scripted_answers="$root/redteam/scripted_answers" --tree noinit_ram="$root/redteam/noinit_ram" \
    --setting s1:"LAB_LEVEL=3 YK_SEED=1" --setting s2:"LAB_LEVEL=3 YK_SEED=2" --out "$out/l3"
python3 -m labkit.matrix prepare --reference "$root/reference/firmware-l4" --patches "$out/p4" --strip 3 \
    --tree starter="$root/firmware-l4" \
    --setting l4s1:"LAB_LEVEL=4 YK_SEED=1" --setting l4s2:"LAB_LEVEL=4 YK_SEED=2" --out "$out/l4"
rm -r "$out/p3" "$out/p4"
# References, starters and the early end first: if one of them is wrong, stop the batch.
{
    sed "s,\tbase\t,\tl3/base\t,; s,base=base,base=l3/base,; s,overlay=,overlay=l3/," "$out/l3/ROWS.tsv"
    sed "1d; s,\tbase\t,\tl4/base\t,; s,base=base,base=l4/base,; s,overlay=,overlay=l4/," "$out/l4/ROWS.tsv"
    # The same seed twice more, and a tenth of the time per power-up (margin of the 1 s).
    printf 'determinism@b\tl3/base\tLAB_LEVEL=3 YK_SEED=1\ndeterminism@c\tl3/base\tLAB_LEVEL=3 YK_SEED=1\n'
    printf 'l4_determinism@b\tl4/base\tLAB_LEVEL=4 YK_SEED=1\nl4_determinism@c\tl4/base\tLAB_LEVEL=4 YK_SEED=1\n'
    printf 'power_on@tenth\tl3/base\tLAB_LEVEL=3 YK_SEED=1 YK_POWER_ON=0.1\n'
} | awk 'NR == 1 {print; next} /^(reference|starter|(l4_)?busy_after_done)@/ {print; next} {late = late $0 "\n"} END {printf "%s", late}' >"$out/ROWS.tsv"
