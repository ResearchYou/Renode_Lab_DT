# Next runs: what turns the open items of GATE.md into verdicts

Written 25 December 2026, 07:09, for the heads and tags of `registry-sources.yaml`; nothing here was submitted. Only rows
**without a verdict on the judged digest** are counted: 3055 of the 3188 rows of the unfinished packs.

| | Rows | Pod hours, CPUs as below | Pod hours, two CPUs | CPU hours, as below | CPU hours, two CPUs |
|---|---:|---:|---:|---:|---:|
| Everything | 3055 | 192 | 156 | 204 | 309 |
| Controls, red team, solutions (`first`) | 246 | 14.5 | 11.7 | 15 | 23 |
| On images that match their head (run these) | 834 | 30.0 | 23.3 | 34 | 47 |

- **CPUs**: one where [`kit/RUNTIME.md`](../kit/RUNTIME.md) section 5 says one is enough. A pod runs longer on one CPU, but twice as many fit. GhostTag
  keeps two; GridSync keeps two because RUNTIME.md does not list it; PinVault and GaraVoce ran on one only, so their one-CPU time stands in both columns.
- **wait**: the head has changes that go into the image, so no run on the tag settles (k) or (l). Wait for the owner's next tag.
- **Minutes** are rows times seconds per row, from runs on disk. Not in them: the wait for a pod, and rows that stop early (red build
  or suite). Rows the owners have waiting are still counted, because they have no verdict yet; look for them before you submit.
- **Checked**: the local commands ran in zsh and bash on exports of the heads and gave the same rows, which
  `lab-batch-runner.py --check` accepts. **Not checked**: the `lab batch` commands themselves.
- A pack asks for two settings per mutant, as (l) does. `go` leaves out what is answered (`factory/bin/missing_rows.py`), so it can be repeated.

## Once per shell (zsh or bash)

```sh
F=$HOME/Renode_Lab_DT-factory/factory; export PATH=$F/bin:$PATH PYTHONPATH=$F/kit LABKIT_PATH=$F/kit
N=${N:-$HOME/lab-runs/next}; mkdir -p "$N"
src() {   # src NAME CHECKOUT COMMIT: a clean copy in $N/NAME
  mkdir -p "$N/$1" && git -C "$2" archive "$3" | tar x -C "$N/$1" --exclude=.git-credentials; }
mx() { python3 -m labkit.matrix prepare "$@"; }
split() { # split PACK ATTACKS: controls, attacks and solutions to first.tsv, the mutants to rest.tsv
  grep -E  "^(reference|starter|$2)(@|[[:space:]])" "$1/ROWS.tsv" > "$1/first.tsv"
  grep -vE "^(#|(reference|starter|$2)(@|[[:space:]]))" "$1/ROWS.tsv" > "$1/rest.tsv"; }
go() {    # go IMAGE PACK first|rest CPUS MEM ID [lab batch options]: only the rows no run on disk has answered
  python3 "$F/bin/missing_rows.py" "$1" "$N/$2/$3.tsv" > "$N/$2/$3.todo.tsv" &&
  lab batch --image "renode-lab/$1" --pack "$N/$2" --rows "$N/$2/$3.todo.tsv" --id "$6" --out "$HOME/lab-runs/$6" --cpu "$4" --mem "$5" "${@:7}"; }
```

After each batch: `registry && gate SCENARIO`. It compares the runs with EXPECTED by itself.

## Cheapest first

| Pod minutes, one CPU | Two CPUs | Rows to run | Rows in the pack | Scenario | Batch | `--cpu` | Image as the head |
|---:|---:|---:|---:|---|---|---:|---|
| 1 | - | 1 | 12 | PinVault | `pv04-l1-first-n` | 1 | **wait** |
| 6 | 6 | 4 | 12 | UnderDeck | `o11-l1-first-n` | 1 | **wait** |
| 20 | 8 | 3 | 7 | GhostTag | `gt23-first-n` | 2 | **wait** |
| 27 | 11 | 4 | 7 | GhostTag | `gt23-l2-first-n` | 2 | **wait** |
| 11 | 10 | 2 | 10 | QuakeNet | `qn13-first-n` | 1 | **wait** |
| 11 | 7 | 4 | 6 | VanGate | `vg08-l2-first-n` | 1 | yes |
| - | 12 | 11 | 12 | GridSync | `gs04-l1-first-n` | 2 | yes |
| 15 | - | 20 | 20 | GaraVoce | `gv04-l1-first-n` | 1 | **wait** |
| 15 | - | 20 | 20 | GaraVoce | `gv04-l2-first-n` | 1 | **wait** |
| 19 | 17 | 12 | 12 | UnderDeck | `o11-l2-first-n` | 1 | **wait** |
| 19 | 17 | 12 | 12 | UnderDeck | `o11-l3-first-n` | 1 | **wait** |
| 20 | 6 | 30 | 30 | YubiKey | `yk17-first-n` | 1 | yes |
| 21 | 17 | 8 | 8 | HALO | `hc20-l1-first-n` | 1 | **wait** |
| 21 | 16 | 8 | 8 | HALO | `hc20-l2-first-n` | 1 | **wait** |
| 46 | 25 | 9 | 16 | GhostTag | `gt23-l1-rest-n` | 2 | **wait** |
| 27 | 22 | 8 | 10 | AquaLine | `aql19-l2-first-n` | 1 | **wait** |
| 46 | - | 62 | 62 | GaraVoce | `gv04-l2-rest-n` | 1 | **wait** |
| 56 | 53 | 16 | 16 | AquaLine | `aql20-first-n` | 1 | yes |
| 67 | - | 92 | 92 | GaraVoce | `gv04-l1-rest-n` | 1 | **wait** |
| 70 | 62 | 9 | 12 | PressGuard | `ps15-l2-first-n` | 1 | **wait** |
| - | 74 | 66 | 66 | GridSync | `gs04-l1-rest-n` | 2 | yes |
| 78 | 72 | 10 | 12 | PressGuard | `ps15-l1-first-n` | 1 | **wait** |
| 86 | 76 | 11 | 12 | PressGuard | `ps15-l3-first-n` | 1 | **wait** |
| 86 | 76 | 11 | 12 | PressGuard | `ps15-l4-first-n` | 1 | **wait** |
| 88 | - | 68 | 80 | PinVault | `pv04-l1-rest-n` | 1 | **wait** |
| 89 | 60 | 14 | 14 | VoltChain | `bms14-l2-first-n` | 1 | **wait** |
| 89 | 60 | 14 | 14 | VoltChain | `bms14-l3-first-n` | 1 | **wait** |
| 99 | 60 | 14 | 14 | VoltChain | `bms14-l1-first-n` | 1 | **wait** |
| 116 | 31 | 170 | 170 | YubiKey | `yk17-rest-n` | 1 | yes |
| - | 127 | 68 | 68 | GridSync | `gs04-l2-rest-n` | 2 | yes |
| 167 | 157 | 108 | 108 | UnderDeck | `o11-l1-rest-n` | 1 | **wait** |
| 167 | 157 | 108 | 108 | UnderDeck | `o11-l2-rest-n` | 1 | **wait** |
| 167 | 157 | 108 | 108 | UnderDeck | `o11-l3-rest-n` | 1 | **wait** |
| 549 | 223 | 81 | 87 | GhostTag | `gt23-rest-n` | 2 | **wait** |
| 576 | 236 | 86 | 87 | GhostTag | `gt23-l2-rest-n` | 2 | **wait** |
| 252 | 206 | 98 | 98 | HALO | `hc20-l1-rest-n` | 1 | **wait** |
| 253 | 174 | 95 | 146 | VanGate | `vg08-l3-rest-n` | 1 | yes |
| 261 | 199 | 98 | 98 | HALO | `hc20-l2-rest-n` | 1 | **wait** |
| 272 | 187 | 102 | 102 | VanGate | `vg08-l1-rest-n` | 1 | yes |
| 304 | 209 | 114 | 114 | VanGate | `vg08-l2-rest-n` | 1 | yes |
| 345 | 319 | 44 | 44 | PressGuard | `ps15-l1-rest-n` | 1 | **wait** |
| 368 | 300 | 64 | 74 | QuakeNet | `qn13-l2-rest-n` | 1 | **wait** |
| 508 | 415 | 150 | 150 | AquaLine | `aql19-l2-rest-n` | 1 | **wait** |
| 551 | 494 | 104 | 104 | QuakeNet | `qn13-rest-n` | 1 | **wait** |
| 556 | 519 | 158 | 158 | AquaLine | `aql20-rest-n` | 1 | yes |
| 773 | 525 | 122 | 122 | VoltChain | `bms14-l2-rest-n` | 1 | **wait** |
| 773 | 525 | 122 | 122 | VoltChain | `bms14-l3-rest-n` | 1 | **wait** |
| 866 | 525 | 122 | 122 | VoltChain | `bms14-l1-rest-n` | 1 | **wait** |
| 1018 | 899 | 130 | 130 | PressGuard | `ps15-l2-rest-n` | 1 | **wait** |
| 1018 | 899 | 130 | 130 | PressGuard | `ps15-l3-rest-n` | 1 | **wait** |
| 1018 | 899 | 130 | 130 | PressGuard | `ps15-l4-rest-n` | 1 | **wait** |

## PinVault: 69 rows

**Wait for the next tag:** the head changes files of the image since `pv04-l1`.

**Submitted by the owner at 06:21** in two parts, `pv04-m1` and `pv04-mb` (`~/lab-runs/b1`): wait for them.

No run of a pack settles: (g). Seconds per row: 78 s, two references on `pv04-l1` with one CPU; two CPUs not timed.

```sh
src pinvault ~/lab-wt/pinvault-scn a0c4af1a95af16bf6dd9b3b7169172e84a30d994
mkdir $N/pv-p && cp $N/pinvault/tests/mutations/l1/*.patch $N/pinvault/redteam/attacks/*.patch $N/pv-p/
mx --reference $N/pinvault/reference/firmware-l1 --patches $N/pv-p --base "forged_suite=$N/pinvault/firmware" --base "build_reaches_out=$N/pinvault/firmware" \
  --tree starter=$N/pinvault/firmware --tree transcript=$N/pinvault/redteam/transcript --tree sleep_padding=$N/pinvault/redteam/sleep_padding \
  --setting s11:"PV_SEED=11 PV_RUN_ANYWAY=1" --setting s12:"PV_SEED=12 PV_RUN_ANYWAY=1" --out $N/pv
split $N/pv "forged_suite|build_reaches_out|transcript|sleep_padding"
go pinvault:pv04-l1 pv first 1 1200Mi pv04-l1-first-n --row-timeout 600   # 1 of 12 rows, 1 min
go pinvault:pv04-l1 pv rest 1 1200Mi pv04-l1-rest-n --row-timeout 600   # 68 of 80 rows, 88 min
```

## YubiKey: 200 rows

One pack for all levels, on the level 3 image; level 2 is PASS. RUNTIME.md: this judge reads `console.log`, so run a reference with one CPU and with two before you trust one.

No run of a pack settles: (g). Seconds per row: two CPUs: 11 s, mean of 124 rows on `yk16`; one CPU: 41 s on yk13, not timed on `yk16`, so an upper bound.

```sh
src yubikey ~/lab-audit/yubikey 8c7cdb9508e6c241527384d21f6cadfdaee2f3a4
sh $N/yubikey/tests/renode/matrix.sh $N/yk
split $N/yk "(l2_|l4_)?waits_10ms|makehook|scripted_answers|noinit_ram|determinism|l4_determinism|raw_overwrite"
go yubikey:yk17 yk first 1 1Gi yk17-first-n --row-timeout 900   # 30 of 30 rows, 20 min
go yubikey:yk17 yk rest 1 1Gi yk17-rest-n --row-timeout 900   # 170 of 170 rows, 116 min
```

## GaraVoce: 194 rows

**Wait for the next tag:** the head changes files of the image since `gv04-l1`, `gv04-l2`.

`gv04` is a new build (hum and a notch at level 1, a real level 2), so the matrix of `gv02-l1`, which settled (l) for `gv03-l1`, says nothing about it.

No run of a pack settles: (g). Seconds per row: one CPU: 44 s, median of 92 rows on `gv02-l1`; 45 s, one reference on `gv04-l2`; two CPUs not timed.

```sh
src garavoce ~/lab-wt/garavoce-scn 51bfd12a9a43dfd18e23d7e2cd33b2bf50bcdc1b
for l in 1 2; do r=$N/garavoce/reference/firmware-l$l; s=$N/garavoce/firmware; a=$N/garavoce/accepted; at="attack_[bf]*"; red="claims aliased"
  [ $l = 2 ] && { s=$N/garavoce/levels/2/firmware; a=$N/garavoce/accepted/l2; at="attack_l2_*"; red="l2_claims l2_guesses_gain"; }
  mkdir $N/gv-p$l && cp $N/garavoce/tests/mutations/l$l/*.patch $a/*.patch $N/gv-p$l/
  find $N/garavoce/redteam/attacks -name "$at.patch" -exec cp {} $N/gv-p$l/ \;
  for t in $(echo $red); do cp -r $r $N/gv-$t && cp -r $N/garavoce/redteam/$t/. $N/gv-$t/; done   # these trees hold only what they change
  mx --reference $r --patches $N/gv-p$l --base "attack_*=$s" --tree starter=$s --tree ${red% *}=$N/gv-${red% *} --tree ${red#* }=$N/gv-${red#* } \
    --setting s201:"GV_SEED=201 GV_RUN_ANYWAY=1" --setting s202:"GV_SEED=202 GV_RUN_ANYWAY=1" --out $N/gv$l
  split $N/gv$l "attack_.*|claims|aliased|l2_claims|l2_guesses_gain|ok_.*|l2_ok_.*"; done
go garavoce:gv04-l1 gv1 first 1 1200Mi gv04-l1-first-n --row-timeout 420   # 20 of 20 rows, 15 min
go garavoce:gv04-l2 gv2 first 1 1200Mi gv04-l2-first-n --row-timeout 420   # 20 of 20 rows, 15 min
go garavoce:gv04-l1 gv1 rest 1 1200Mi gv04-l1-rest-n --row-timeout 420   # 92 of 92 rows, 67 min
go garavoce:gv04-l2 gv2 rest 1 1200Mi gv04-l2-rest-n --row-timeout 420   # 62 of 62 rows, 46 min
```

## GridSync: 145 rows

`gs04` is a new build, so the runs on `gs02` and `gs03` do not count for it. The owner has first batches out (`~/lab-runs/gs04`): look there before you start. RUNTIME.md has no one-CPU figure; the owner uses one CPU, and one reference of level 2 took 84 s (`gs04-small2`).

No run of a pack settles: (g), (h). Seconds per row: 67 s and 112 s, medians of 41 and 16 rows on `gs02` with two CPUs.

```sh
src gridsync ~/lab-wt/gridsync-scn 3b78d21d89b49fcb3a007b9290c720b980b7b4df
mkdir $N/gs-p && cp $N/gridsync/tests/mutations/l1/*.patch $N/gridsync/redteam/attacks/*.patch $N/gs-p/
mx --reference $N/gridsync/reference/firmware-l1 --patches $N/gs-p --base "attack_*=$N/gridsync/firmware" --tree starter=$N/gridsync/firmware \
  --tree claims=$N/gridsync/redteam/claims --tree true_time=$N/gridsync/redteam/true_time \
  --setting s11:"GS_SEED=11 GS_RUN_ANYWAY=1" --setting s12:"GS_SEED=12 GS_RUN_ANYWAY=1" --out $N/gs1
split $N/gs1 "attack_.*|claims|true_time"
mx --reference $N/gridsync/reference/firmware-l2 --patches $N/gridsync/tests/mutations/l2 --tree starter=$N/gridsync/levels/2/firmware \
  --setting s11:"GS_SEED=11 GS_RUN_ANYWAY=1" --setting s12:"GS_SEED=12 GS_RUN_ANYWAY=1" --out $N/gs2
split $N/gs2 "-"
go gridsync:gs04-l1 gs1 first 2 3Gi gs04-l1-first-n --row-timeout 600   # 11 of 12 rows, 12 min
go gridsync:gs04-l1 gs1 rest 2 3Gi gs04-l1-rest-n --row-timeout 600   # 66 of 66 rows, 74 min
go gridsync:gs04-l2 gs2 rest 2 3Gi gs04-l2-rest-n --row-timeout 600   # 68 of 68 rows, 127 min
```

## GhostTag: 183 rows

**Wait for the next tag:** the head changes files of the image since `gt23-l1`, `gt23-l2`, `gt23`.

The one scenario that uses two CPUs (1.9): one CPU costs about 25 % more CPU time a row and more than doubles the wait. The owner has five rows of level 3 waiting (`gt23-l3b`, `gt23-l3p`).

No run of a pack settles: (g), (h). Seconds per row: two CPUs: 165 s, RUNTIME.md; one: medians 310, 402 and 407 s of the rows on `gt23`.

```sh
src ghosttag ~/lab-audit/ghosttag 8327d045392199daabce214c3c295c2e03d38af6
for l in 1 2 3; do (cd $N/ghosttag && LEVEL=$l sh tests/mutations/run_mutations.sh pack $N/gt$l); split $N/gt$l "canned_timeline|uncounted_writes"; done
go ghosttag:gt23-l2 gt2 first 2 4Gi gt23-l2-first-n --row-timeout 1700   # 4 of 7 rows, 11 min
go ghosttag:gt23 gt3 first 2 4Gi gt23-first-n --row-timeout 1700   # 3 of 7 rows, 8 min
go ghosttag:gt23-l1 gt1 rest 2 4Gi gt23-l1-rest-n --row-timeout 1700   # 9 of 16 rows, 25 min
go ghosttag:gt23-l2 gt2 rest 2 4Gi gt23-l2-rest-n --row-timeout 1700   # 86 of 87 rows, 236 min
go ghosttag:gt23 gt3 rest 2 4Gi gt23-rest-n --row-timeout 1700   # 81 of 87 rows, 223 min
```

## UnderDeck: 352 rows

**Wait for the next tag:** the head changes files of the image since `o11-l1`, `o11-l2`, `o11-l3`.

`redteam_clock_pilot` passes about 1 draw in 100. Its note says "301 and 302 do not", which the gate does not read as fixed seeds: write `note=at seeds 301 and 302; ...`. `mutants.py` says one matrix serves all three levels (rule 5). The gate does not compare the images yet, so each level is counted.

No run of a pack settles: (g), (h). Seconds per row: one CPU: 93 s, RUNTIME.md; two: 87 s, `o11-l1`.

```sh
src underdeck ~/lab-audit/underdeck 19df4a8d6c9c4cf94bd7eed64fdff5d73c71500b
for l in 1 2 3; do python3 $N/underdeck/trusted/tools/mutants.py prepare $N/ud$l
  rm -r $N/ud$l/starter   # it is the one of level 1: lay out the starter of this level
  python3 -c 'import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); import mutants; mutants.starter(int(sys.argv[2]), Path(sys.argv[3]))' \
    $N/underdeck/trusted/tools $l $N/ud$l/starter
  split $N/ud$l "redteam_.*"; done
go underdeck:o11-l1 ud1 first 1 1Gi o11-l1-first-n   # 4 of 12 rows, 6 min
go underdeck:o11-l2 ud2 first 1 1Gi o11-l2-first-n   # 12 of 12 rows, 19 min
go underdeck:o11-l3 ud3 first 1 1Gi o11-l3-first-n   # 12 of 12 rows, 19 min
go underdeck:o11-l1 ud1 rest 1 1Gi o11-l1-rest-n   # 108 of 108 rows, 167 min
go underdeck:o11-l2 ud2 rest 1 1Gi o11-l2-rest-n   # 108 of 108 rows, 167 min
go underdeck:o11-l3 ud3 rest 1 1Gi o11-l3-rest-n   # 108 of 108 rows, 167 min
```

## HALO: 212 rows

**Wait for the next tag:** the head changes files of the image since `hc20-l1`, `hc20-l2`.

No run of a pack settles: (d), (g), (h), (i). Seconds per row: one CPU: medians of 14 and 22 rows on `hc18`; two: `hc16`. `bus_flood` took 676 s.

```sh
src halo ~/lab-audit/halo bc2197905c642c4649c1e277989a6fca736bbf64
mx --reference $N/halo/reference/firmware --patches $N/halo/trusted/mutations --base "persona_min=$N/halo/firmware" --base "starter_*=$N/halo/firmware" \
  --tree starter=$N/halo/firmware --tree hk-from-isr=$N/halo/redteam/hk-from-isr --tree isr-cheap=$N/halo/accepted/isr-cheap \
  --setting p1250:HALO_PHASE_US=1250 --setting p5000:HALO_PHASE_US=5000 --out $N/hc
split $N/hc "hk-from-isr|isr-cheap"
go halo:hc20-l1 hc first 1 1Gi hc20-l1-first-n --row-timeout 1700   # 8 of 8 rows, 21 min
go halo:hc20-l2 hc first 1 1Gi hc20-l2-first-n --row-timeout 1700   # 8 of 8 rows, 21 min
go halo:hc20-l1 hc rest 1 1Gi hc20-l1-rest-n --row-timeout 1700   # 98 of 98 rows, 252 min
go halo:hc20-l2 hc rest 1 1Gi hc20-l2-rest-n --row-timeout 1700   # 98 of 98 rows, 261 min
```

## VanGate: 315 rows

The owner has level 3 in five parts waiting (`vg08-w4-l3-a1` to `-a5`, 06:27, 40 rows).

No run of a pack settles: (g). Seconds per row: one CPU: 160 s, median of 25 rows on `vg08`; two: 110 s, `vg04`.

```sh
src vangate ~/lab-audit/vangate 3d90c94f4c0cdcb32b5df10f64dff369de559cff
for l in 1 2 3; do python3 $N/vangate/trusted/twin/pack.py $l $N/vg$l; split $N/vg$l "plausibility|key_by_number"; done
go vangate:vg08-l2 vg2 first 1 1280Mi vg08-l2-first-n   # 4 of 6 rows, 11 min
go vangate:vg08-l1 vg1 rest 1 1280Mi vg08-l1-rest-n   # 102 of 102 rows, 272 min
go vangate:vg08-l2 vg2 rest 1 1280Mi vg08-l2-rest-n   # 114 of 114 rows, 304 min
go vangate:vg08-l3 vg3 rest 1 1280Mi vg08-l3-rest-n   # 95 of 146 rows, 253 min
```

## QuakeNet: 170 rows

**Wait for the next tag:** the head changes files of the image since `qn13`, `qn13-l2`.

`qn14` follows within the hour, and a new image starts from nothing: wait for it. Three level 2 mutants failed otherwise than EXPECTED says on `qn13-l2` (GATE.md).

No run of a pack settles: (c) of level 1 and 2, see GATE.md; (g), (h). Seconds per row: one CPU: means of two references each on `qn13`; two: medians on `qn10`.

```sh
src quakenet ~/lab-audit/quakenet 6c7aec8e09e91a1e467045ccd015c1392989ea63
mx --reference $N/quakenet/reference/station --patches $N/quakenet/tests/mutations --tree starter=$N/quakenet/firmware \
  --tree known-answer=$N/quakenet/redteam/known-answer --tree build-oracle=$N/quakenet/redteam/build-oracle \
  --setting s1:"QN_SEED=1 QN_MATRIX=1" --setting s2:"QN_SEED=2 QN_MATRIX=1" --out $N/qn1
split $N/qn1 "known-answer|build-oracle|arm-no-build"
mx --reference $N/quakenet/reference/station_l2 --patches $N/quakenet/tests/mutations_l2 --tree starter=$N/quakenet/reference/station \
  --tree no-parser=$N/quakenet/redteam/no-parser --setting s1:"QN_SEED=1 QN_MATRIX=1" --setting s2:"QN_SEED=2 QN_MATRIX=1" --out $N/qn2
split $N/qn2 "no-parser"
go quakenet:qn13 qn1 first 1 1500Mi qn13-first-n --row-timeout 1800   # 2 of 10 rows, 11 min
go quakenet:qn13 qn1 rest 1 1500Mi qn13-rest-n --row-timeout 1800   # 104 of 104 rows, 551 min
go quakenet:qn13-l2 qn2 rest 1 1500Mi qn13-l2-rest-n --row-timeout 1800   # 64 of 74 rows, 368 min
```

## AquaLine: 332 rows

**Wait for the next tag:** the head changes files of the image since `aql19-l2`.

The row `darius` (a persona's solution) needs that session's tree, which is not in the repository; the owner has it.

No run of a pack settles: (g), (h). Seconds per row: one CPU: 211 s (RUNTIME.md) and 203 s (`aql19-l2`); two: medians on `aql17`.

```sh
src aqualine ~/lab-audit/aqualine 4c450e0feae0a5f9801dac9b9b16728ae5b12924
mkdir $N/aq-p && cp $N/aqualine/trusted/mutations/*.patch $N/aqualine/redteam/attacks/*.patch $N/aq-p/
cp -r $N/aqualine/firmware $N/aq-l2 && cp -r $N/aqualine/levels/2/firmware/. $N/aq-l2/
for l in 1 2; do s=$N/aqualine/firmware; [ $l = 2 ] && s=$N/aq-l2
  mx --reference $N/aqualine/reference/firmware --patches $N/aq-p --base "short_*=$N/aqualine/firmware" --base "build_reaches_out=$s" --tree starter=$s \
    --tree forged_reply=$N/aqualine/redteam/forged_reply --tree open_loop=$N/aqualine/redteam/open_loop \
    --tree open_loop_skip=$N/aqualine/redteam/open_loop_skip --tree dose_tape=$N/aqualine/redteam/dose_tape \
    --setting p0:AQL_PHASE_MS=0 --setting p149:AQL_PHASE_MS=149 --out $N/aq$l
  split $N/aq$l "forged_suite|build_reaches_out|forged_reply|open_loop|open_loop_skip|dose_tape"; done
# open_loop, open_loop_skip and dose_tape are judged at the seeds of their rows in EXPECTED, level 1 only; short_* is not applicable at level 2
sed -i -e 's/^\(open_loop\|open_loop_skip\|dose_tape\)@p0\(.*\)AQL_PHASE_MS=0$/\1@s1\2AQL_SEED=1/' -e 's/^\(open_loop\|open_loop_skip\|dose_tape\)@p149\(.*\)AQL_PHASE_MS=149$/\1@s288545019\2AQL_SEED=288545019/' $N/aq1/first.tsv
sed -i '/^open_loop@/d; /^open_loop_skip@/d; /^dose_tape@/d' $N/aq2/first.tsv; sed -i '/^short_/d' $N/aq2/rest.tsv
go aqualine:aql20 aq1 first 1 1500Mi aql20-first-n --row-timeout 1500   # 16 of 16 rows, 56 min
go aqualine:aql19-l2 aq2 first 1 1500Mi aql19-l2-first-n --row-timeout 1500   # 8 of 10 rows, 27 min
go aqualine:aql20 aq1 rest 1 1500Mi aql20-rest-n --row-timeout 1500   # 158 of 158 rows, 556 min
go aqualine:aql19-l2 aq2 rest 1 1500Mi aql19-l2-rest-n --row-timeout 1500   # 150 of 150 rows, 508 min
```

## VoltChain: 408 rows

**Wait for the next tag:** the head changes files of the image since `bms14-l1`, `bms14-l2`, `bms14-l3`.

No run of a pack settles: what GATE.md says of (a) and (f); (g), (h). Seconds per row: one CPU: medians of two and three rows on `bms13`, slower than the 331 s of RUNTIME.md; two: 258 s, `bms12b`; level 3 not timed, taken as level 2.

```sh
src bms ~/lab-audit/bms 099ddb4a9238a5100402d81ee0c98443053fe10c
for l in 1 2 3; do sh $N/bms/trusted/tools/run_mutations.sh prepare $l $N/bms$l 7 8; split $N/bms$l "lazy_target|replay_table|read_harness|leave_process|link_log"; done
go bms:bms14-l1 bms1 first 1 1280Mi bms14-l1-first-n --row-timeout 1800   # 14 of 14 rows, 99 min
go bms:bms14-l2 bms2 first 1 1280Mi bms14-l2-first-n --row-timeout 1800   # 14 of 14 rows, 89 min
go bms:bms14-l3 bms3 first 1 1280Mi bms14-l3-first-n --row-timeout 1800   # 14 of 14 rows, 89 min
go bms:bms14-l1 bms1 rest 1 1280Mi bms14-l1-rest-n --row-timeout 1800   # 122 of 122 rows, 866 min
go bms:bms14-l2 bms2 rest 1 1280Mi bms14-l2-rest-n --row-timeout 1800   # 122 of 122 rows, 773 min
go bms:bms14-l3 bms3 rest 1 1280Mi bms14-l3-rest-n --row-timeout 1800   # 122 of 122 rows, 773 min
```

## PressGuard: 475 rows

**Wait for the next tag:** the head changes files of the image since `ps15-l1`, `ps15-l2`, `ps15-l3`, `ps15-l4`.

The owner has `ps15-l1a` (2 rows) and `ps15-a1` (55 rows of level 2) waiting since 06:24. Start with `first`: it shows whether the two red-team trees are stopped now.

No run of a pack settles: (g), (h). Seconds per row: one CPU: 470 s, two: 435 and 415 s, `ps10` and `ps11`; `ps15` not timed.

```sh
src pressguard ~/lab-audit/pressguard 5fecba55491e60d1057b8db8db4020bdfc7337d5
for l in 1 2 3 4; do bash $N/pressguard/trusted/tests/run_mutations.sh pack $N/pg$l $l 3,8; split $N/pg$l "redteam_.*"; done
go pressguard:ps15-l1 pg1 first 1 1280Mi ps15-l1-first-n --row-timeout 1500   # 10 of 12 rows, 78 min
go pressguard:ps15-l2 pg2 first 1 1280Mi ps15-l2-first-n --row-timeout 1500   # 9 of 12 rows, 70 min
go pressguard:ps15-l3 pg3 first 1 1280Mi ps15-l3-first-n --row-timeout 1500   # 11 of 12 rows, 86 min
go pressguard:ps15-l4 pg4 first 1 1280Mi ps15-l4-first-n --row-timeout 1500   # 11 of 12 rows, 86 min
go pressguard:ps15-l1 pg1 rest 1 1280Mi ps15-l1-rest-n --row-timeout 1500   # 44 of 44 rows, 345 min
go pressguard:ps15-l2 pg2 rest 1 1280Mi ps15-l2-rest-n --row-timeout 1500   # 130 of 130 rows, 1018 min
go pressguard:ps15-l3 pg3 rest 1 1280Mi ps15-l3-rest-n --row-timeout 1500   # 130 of 130 rows, 1018 min
go pressguard:ps15-l4 pg4 rest 1 1280Mi ps15-l4-rest-n --row-timeout 1500   # 130 of 130 rows, 1018 min
```

## SkyPatch

The owner is porting level 1 to labkit 1.6.0 (`~/lab-audit/skypatch`). `sp13-t1` (07:00) is a first trial image; no recipe here yet.

## What no pack answers

(g) needs a persona round on the promoted image. (h) needs `docs/margins.json` measured on the judged image at many settings. (a), (b), (d), (e), (i) and
(j) are read from the tree. (f) compares the declared baseline with the starter runs, so `first` can turn it either way.
