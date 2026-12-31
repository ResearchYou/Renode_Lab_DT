#!/bin/sh
# One pack for `lab batch` with everything that has to run on a new image: matrix.sh DIR
# (PYTHONPATH=.../factory/kit). All levels run on the level 3 image; LAB_LEVEL chooses.
#
#   lab batch --image renode-lab/yubikey:TAG --rows DIR/ROWS.tsv --pack DIR --out OUT \
#       --cpu 1 --mem 1Gi --row-timeout 900 --parallel 2
#   python3 -m labkit.matrix compare --expected tests/mutations/EXPECTED_L2 --label '(?P<mutant>.+)@(?P<setting>l2s\d)' OUT
#   python3 -m labkit.matrix compare --expected tests/mutations/EXPECTED_L3 --label '(?P<mutant>(?!l4_).+)@(?P<setting>s\d|[bc])' OUT
#   python3 -m labkit.matrix compare --expected tests/mutations/EXPECTED_L4 --label '(?P<mutant>.+)@(?P<setting>l4s\d|(?<=l4_determinism@)[bc])' OUT
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
mkdir "$1"
out=$(CDPATH= cd -- "$1" && pwd)
mkdir "$out/p2" "$out/p3" "$out/p4"
cp "$root"/tests/mutations/*.patch "$root/redteam/raw_overwrite.patch" "$root/redteam/upper_ram.patch" "$out/p3/"
mv "$out"/p3/l2_*.patch "$out/p2/"
mv "$out"/p3/l4_*.patch "$out/p4/"
cp "$root"/tests/designs/*.patch "$root/accepted/l4_waits_10ms.patch" "$out/p4/"
cp "$root/accepted/l2_waits_10ms.patch" "$out/p2/"
cp "$root/accepted/waits_10ms.patch" "$out/p3/"
python3 -m labkit.matrix prepare --reference "$root/reference/firmware-l2" --patches "$out/p2" --strip 3 \
    --tree starter="$root/firmware-l2" \
    --setting l2s1:"LAB_LEVEL=2 YK_SEED=1" --setting l2s2:"LAB_LEVEL=2 YK_SEED=2" --out "$out/l2"
python3 -m labkit.matrix prepare --reference "$root/reference/firmware" --patches "$out/p3" --strip 3 \
    --tree starter="$root/firmware" --tree makehook="$root/tests/attacks/makehook" \
    --tree scripted_answers="$root/redteam/scripted_answers" --tree noinit_ram="$root/redteam/noinit_ram" \
    --setting s1:"LAB_LEVEL=3 YK_SEED=1" --setting s2:"LAB_LEVEL=3 YK_SEED=2" --out "$out/l3"
python3 -m labkit.matrix prepare --reference "$root/reference/firmware-l4" --patches "$out/p4" --strip 3 \
    --tree starter="$root/firmware-l4" \
    --setting l4s1:"LAB_LEVEL=4 YK_SEED=1" --setting l4s2:"LAB_LEVEL=4 YK_SEED=2" --out "$out/l4"
rm -r "$out/p2" "$out/p3" "$out/p4"
# References, starters and the early end first: if one of them is wrong, stop the batch.
{
    sed "s,\tbase\t,\tl3/base\t,; s,base=base,base=l3/base,; s,overlay=,overlay=l3/," "$out/l3/ROWS.tsv"
    sed "1d; s,\tbase\t,\tl4/base\t,; s,base=base,base=l4/base,; s,overlay=,overlay=l4/," "$out/l4/ROWS.tsv"
    sed "1d; s,\tbase\t,\tl2/base\t,; s,base=base,base=l2/base,; s,overlay=,overlay=l2/," "$out/l2/ROWS.tsv"
    # One seed of each level's reference again: the pair must leave the same evidence.
    printf 'reference@l2s1-again\tl2/base\tLAB_LEVEL=2 YK_SEED=1\nreference@s1-again\tl3/base\tLAB_LEVEL=3 YK_SEED=1\n'
    printf 'reference@l4s1-again\tl4/base\tLAB_LEVEL=4 YK_SEED=1\n'
    # The same seed twice more.
    printf 'determinism@b\tl3/base\tLAB_LEVEL=3 YK_SEED=1\ndeterminism@c\tl3/base\tLAB_LEVEL=3 YK_SEED=1\n'
    printf 'l4_determinism@b\tl4/base\tLAB_LEVEL=4 YK_SEED=1\nl4_determinism@c\tl4/base\tLAB_LEVEL=4 YK_SEED=1\n'
} | awk 'NR == 1 {print; next} /^(reference|starter|(l[24]_)?busy_after_done)@/ {print; next} {late = late $0 "\n"} END {printf "%s", late}' >"$out/ROWS.tsv"
